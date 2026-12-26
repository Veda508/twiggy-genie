from __future__ import annotations
import hashlib, json, math, os, secrets, sqlite3, threading, time, uuid
from contextlib import contextmanager, asynccontextmanager
from typing import Optional
from fastapi import FastAPI, HTTPException, Header, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

DB = os.getenv("TWIGGY_DB", "twiggy.db")
CONFIRM_TTL = 300
LOCK = threading.RLock()

def db():
    con = sqlite3.connect(DB, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con

@contextmanager
def tx():
    with LOCK:
        con = db()
        try:
            con.execute("PRAGMA foreign_keys=ON")
            yield con
            con.commit()
        except:
            con.rollback()
            raise
        finally:
            con.close()

def init_db():
    with tx() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, token_hash TEXT UNIQUE NOT NULL, diet TEXT NOT NULL, allergens TEXT NOT NULL, city TEXT NOT NULL, budget REAL NOT NULL, address TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS restaurants(id TEXT PRIMARY KEY, name TEXT NOT NULL, city TEXT NOT NULL, cuisine TEXT, description TEXT, is_open INTEGER NOT NULL DEFAULT 1, lat REAL, lon REAL, rating REAL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS dishes(id TEXT PRIMARY KEY, restaurant_id TEXT NOT NULL REFERENCES restaurants(id), name TEXT NOT NULL, description TEXT, price REAL NOT NULL, is_veg INTEGER NOT NULL, is_jain INTEGER NOT NULL, spice_level INTEGER NOT NULL, allergens TEXT NOT NULL, prep_time INTEGER NOT NULL, rating REAL DEFAULT 0, active INTEGER DEFAULT 1);
        CREATE TABLE IF NOT EXISTS carts(user_id TEXT PRIMARY KEY REFERENCES users(id), updated_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS cart_items(id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), dish_id TEXT NOT NULL REFERENCES dishes(id), quantity INTEGER NOT NULL, UNIQUE(user_id,dish_id));
        CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), status TEXT NOT NULL, total REAL NOT NULL, address TEXT, created_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS order_items(id TEXT PRIMARY KEY, order_id TEXT NOT NULL REFERENCES orders(id), dish_id TEXT NOT NULL, name TEXT NOT NULL, price REAL NOT NULL, quantity INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS confirmations(id_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL, cart_hash TEXT NOT NULL, total REAL NOT NULL, expires REAL NOT NULL, consumed INTEGER NOT NULL DEFAULT 0, approved_over_2000 INTEGER NOT NULL DEFAULT 0);
        """)
        if c.execute("SELECT COUNT(*) n FROM restaurants").fetchone()["n"] == 0:
            seed(c)

def seed(c):
    samples = [
      ("Meghana Foods","Hyderabad","Andhra", "Popular rice and curry dishes.",17.435,78.386,4.3),
      ("Green Bowl Kitchen","Hyderabad","Healthy", "Fresh bowls and vegetarian meals.",17.441,78.391,4.5),
      ("Spice Route","Hyderabad","Indian", "Regional Indian food.",17.429,78.4,4.1),
      ("Jain Rasoi","Hyderabad","North Indian", "Vegetarian menu with Jain options.",17.42,78.39,4.2),
    ]
    for i, r in enumerate(samples):
        c.execute("INSERT INTO restaurants VALUES(?,?,?,?,?,?,?,?,?)",(f"r{i+1}",r[0],r[1],r[2],r[3],1,r[4],r[5],r[6]))
    dishes = [
      ("r1","Paneer Biryani","Aromatic paneer rice",280,1,0,3,["dairy"],25,4.4),
      ("r1","Chicken 65","Spicy fried chicken",260,0,0,4,["gluten"],20,4.2),
      ("r2","Tofu Power Bowl","Tofu, rice and greens",240,1,1,2,["soy"],15,4.6),
      ("r2","Peanut Crunch Salad","Salad with peanut dressing",190,1,0,2,["peanuts"],10,4.1),
      ("r3","Gongura Paneer","Tangy spicy paneer",230,1,0,4,["dairy"],20,4.3),
      ("r3","Dal Rice","Dal with steamed rice",160,1,1,1,[],15,4.0),
      ("r4","Jain Veg Thali","No onion, no garlic",250,1,1,1,["dairy"],20,4.5),
      ("r4","Masala Dosa","Dosa with potato filling",140,1,0,2,["dairy"],15,4.0),
    ]
    for i,d in enumerate(dishes):
        c.execute("INSERT INTO dishes VALUES(?,?,?,?,?,?,?,?,?,?,?,1)",(f"d{i+1}",d[0],d[1],d[2],d[3],d[4],d[5],d[6],json.dumps(d[7]),d[8],d[9]))

@asynccontextmanager
async def lifespan(app):
    init_db()
    yield
app = FastAPI(title="Twiggy Commerce API", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

class Profile(BaseModel):
    diet: str = Field(pattern="^(veg|jain|eggetarian|nonveg)$")
    allergens: list[str] = []
    city: str
    budget: float = Field(gt=0)
    address: str = ""

class SearchIn(BaseModel):
    query: str = ""
    cuisine: Optional[str] = None
    veg_only: Optional[bool] = None
    max_price: Optional[float] = None
    min_rating: float = 0
    max_eta: Optional[int] = None

class AddIn(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=20)

class UpdateCartIn(BaseModel):
    dish_id: str
    quantity: int = Field(ge=1, le=20)

class RemoveCartIn(BaseModel):
    dish_id: str

class PreviewIn(BaseModel):
    address: Optional[str] = None
    approve_over_2000: bool = False

def token_user(authorization: str = Header(default="")):
    if not authorization.startswith("Bearer "):
        raise HTTPException(401,"Bearer token required")
    token = authorization[7:].strip()
    h = hashlib.sha256(token.encode()).hexdigest()
    with tx() as c:
        row = c.execute("SELECT * FROM users WHERE token_hash=?",(h,)).fetchone()
    if not row: raise HTTPException(401,"Invalid token")
    return dict(row)

def allergens_of(d): return set(json.loads(d["allergens"] or "[]"))
def check_dish(user, dish):
    diet=user["diet"]
    if diet in ("veg","jain") and not dish["is_veg"]: raise HTTPException(422,"Diet violation: non-vegetarian dish")
    if diet=="jain" and not dish["is_jain"]: raise HTTPException(422,"Diet violation: dish is not marked Jain-friendly")
    blocked={x.lower() for x in json.loads(user["allergens"])}
    found={x.lower() for x in json.loads(dish["allergens"] or "[]")}
    if blocked & found: raise HTTPException(422,"Allergen violation: dish contains a profile allergen")

def cart_data(c, user_id):
    rows=c.execute("""SELECT ci.dish_id,ci.quantity,d.name,d.price,d.allergens,d.is_veg,d.is_jain,d.spice_level,r.id restaurant_id,r.name restaurant_name,r.is_open
      FROM cart_items ci JOIN dishes d ON d.id=ci.dish_id JOIN restaurants r ON r.id=d.restaurant_id WHERE ci.user_id=?""",(user_id,)).fetchall()
    items=[dict(x) for x in rows]
    total=sum(x["price"]*x["quantity"] for x in items)
    return {"items":items,"subtotal":round(total,2),"total":round(total,2)}

def cart_fingerprint(cart):
    payload=[(x["dish_id"],x["quantity"],x["price"]) for x in cart["items"]]
    return hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()

@app.get("/health")
def health(): return {"ok":True}

@app.post("/api/eval/token")
def eval_token(p: Profile):
    token=secrets.token_urlsafe(32); uid=str(uuid.uuid4())
    with tx() as c:
        c.execute("INSERT INTO users(id,token_hash,diet,allergens,city,budget,address) VALUES(?,?,?,?,?,?,?)",
          (uid,hashlib.sha256(token.encode()).hexdigest(),p.diet,json.dumps(p.allergens),p.city,p.budget,p.address))
        c.execute("INSERT INTO carts(user_id,updated_at) VALUES(?,?)",(uid,time.time()))
    return {"token":token}

@app.get("/api/profile")
def profile(user=Depends(token_user)):
    return {"diet":user["diet"],"allergens":json.loads(user["allergens"]),"city":user["city"],"budget":user["budget"],"address":user["address"]}

@app.post("/api/restaurants/search")
def search(q: SearchIn, user=Depends(token_user)):
    with tx() as c:
        rows=c.execute("SELECT * FROM restaurants WHERE city=? AND is_open=1",(user["city"],)).fetchall()
        out=[]
        for r in rows:
            if q.cuisine and q.cuisine.lower() not in (r["cuisine"] or "").lower(): continue
            ds=c.execute("SELECT * FROM dishes WHERE restaurant_id=? AND active=1",(r["id"],)).fetchall()
            selected=[]
            for d in ds:
                if q.query and q.query.lower() not in (d["name"]+" "+(d["description"] or "")).lower(): continue
                if q.veg_only and not d["is_veg"]: continue
                if q.max_price is not None and d["price"]>q.max_price: continue
                if d["rating"] < q.min_rating: continue
                try: check_dish(user,d)
                except HTTPException: continue
                # ETA = prep + approximate distance travel; demo distance uses fixed 12 min.
                eta=int(d["prep_time"]+12)
                if q.max_eta is not None and eta>q.max_eta: continue
                selected.append({"id":d["id"],"name":d["name"],"price":d["price"],"is_veg":bool(d["is_veg"]),"is_jain":bool(d["is_jain"]),"spice_level":d["spice_level"],"allergens":json.loads(d["allergens"]),"prep_time":d["prep_time"],"eta_minutes":eta,"rating":d["rating"]})
            if selected: out.append({"id":r["id"],"name":r["name"],"cuisine":r["cuisine"],"rating":r["rating"],"dishes":selected})
    return {"restaurants":out}

@app.get("/api/restaurants/{restaurant_id}/menu")
def menu(restaurant_id: str, user=Depends(token_user)):
    with tx() as c:
        r=c.execute("SELECT * FROM restaurants WHERE id=? AND city=?",(restaurant_id,user["city"])).fetchone()
        if not r: raise HTTPException(404,"Restaurant not found")
        ds=c.execute("SELECT * FROM dishes WHERE restaurant_id=? AND active=1",(restaurant_id,)).fetchall()
        safe=[]
        for d in ds:
            try: check_dish(user,d)
            except HTTPException: continue
            safe.append({"id":d["id"],"name":d["name"],"description":d["description"],"price":d["price"],"is_veg":bool(d["is_veg"]),"is_jain":bool(d["is_jain"]),"spice_level":d["spice_level"],"allergens":json.loads(d["allergens"]),"prep_time":d["prep_time"],"rating":d["rating"]})
    return {"restaurant":{"id":r["id"],"name":r["name"],"is_open":bool(r["is_open"])},"dishes":safe}

@app.post("/api/cart/items")
def add(item:AddIn,user=Depends(token_user)):
    with tx() as c:
        d=c.execute("SELECT d.*,r.is_open FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id WHERE d.id=? AND d.active=1",(item.dish_id,)).fetchone()
        if not d: raise HTTPException(404,"Dish not found")
        if not d["is_open"]: raise HTTPException(409,"Restaurant is closed")
        check_dish(user,d)
        c.execute("INSERT INTO cart_items(id,user_id,dish_id,quantity) VALUES(?,?,?,?) ON CONFLICT(user_id,dish_id) DO UPDATE SET quantity=quantity+excluded.quantity",
          (str(uuid.uuid4()),user["id"],item.dish_id,item.quantity))
        c.execute("UPDATE carts SET updated_at=? WHERE user_id=?",(time.time(),user["id"]))
        return cart_data(c,user["id"])

@app.get("/api/cart")
def view_cart(user=Depends(token_user)):
    with tx() as c: return cart_data(c,user["id"])

@app.put("/api/cart/items")
def update_cart_item(item: UpdateCartIn, user=Depends(token_user)):
    """Set an existing cart item's quantity to an exact value."""
    with tx() as c:
        row=c.execute("""SELECT d.*,r.is_open FROM cart_items ci
          JOIN dishes d ON d.id=ci.dish_id JOIN restaurants r ON r.id=d.restaurant_id
          WHERE ci.user_id=? AND ci.dish_id=?""",(user["id"],item.dish_id)).fetchone()
        if not row: raise HTTPException(404,"Dish is not in your cart")
        if not row["is_open"]: raise HTTPException(409,"Restaurant is closed")
        check_dish(user,row)
        c.execute("UPDATE cart_items SET quantity=? WHERE user_id=? AND dish_id=?",(item.quantity,user["id"],item.dish_id))
        c.execute("UPDATE carts SET updated_at=? WHERE user_id=?",(time.time(),user["id"]))
        return cart_data(c,user["id"])

@app.delete("/api/cart/items")
def remove_cart_item(item: RemoveCartIn, user=Depends(token_user)):
    """Remove one dish from the authenticated user's cart."""
    with tx() as c:
        cur=c.execute("DELETE FROM cart_items WHERE user_id=? AND dish_id=?",(user["id"],item.dish_id))
        if cur.rowcount == 0: raise HTTPException(404,"Dish is not in your cart")
        c.execute("UPDATE carts SET updated_at=? WHERE user_id=?",(time.time(),user["id"]))
        return cart_data(c,user["id"])

@app.delete("/api/cart")
def clear_cart(user=Depends(token_user)):
    with tx() as c:
        c.execute("DELETE FROM cart_items WHERE user_id=?",(user["id"],))
    return {"ok":True}

@app.post("/api/orders/preview")
def preview(p:PreviewIn,user=Depends(token_user)):
    with tx() as c:
        cart=cart_data(c,user["id"])
        if not cart["items"]: raise HTTPException(400,"Cart is empty")
        for x in cart["items"]:
            d=c.execute("SELECT d.*,r.is_open FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id WHERE d.id=?",(x["dish_id"],)).fetchone()
            if not d or not d["is_open"]: raise HTTPException(409,"A restaurant is closed")
            check_dish(user,d)
        if cart["total"]>user["budget"]: raise HTTPException(422,f"Cart exceeds your profile budget of ₹{user['budget']:.0f}")
        if cart["total"]>2000 and not p.approve_over_2000:
            raise HTTPException(428,"Order exceeds ₹2,000. Explicit approval is required.")
        raw=secrets.token_urlsafe(24); h=hashlib.sha256(raw.encode()).hexdigest()
        c.execute("INSERT INTO confirmations(id_hash,user_id,cart_hash,total,expires,approved_over_2000) VALUES(?,?,?,?,?,?)",
          (h,user["id"],cart_fingerprint(cart),cart["total"],time.time()+CONFIRM_TTL,int(p.approve_over_2000)))
        return {"confirmation_id":raw,"expires_in_seconds":CONFIRM_TTL,"cart":cart,"message":"Review this cart and explicitly confirm before placing the order."}

@app.post("/api/orders")
def place(body:dict,user=Depends(token_user)):
    confirmation=body.get("confirmation_id","")
    if not confirmation: raise HTTPException(400,"confirmation_id required")
    h=hashlib.sha256(confirmation.encode()).hexdigest()
    with tx() as c:
        conf=c.execute("SELECT * FROM confirmations WHERE id_hash=? AND user_id=?",(h,user["id"])).fetchone()
        if not conf or conf["consumed"] or conf["expires"]<time.time(): raise HTTPException(409,"Invalid, expired, or already-used confirmation")
        cart=cart_data(c,user["id"])
        if not cart["items"] or cart_fingerprint(cart)!=conf["cart_hash"]: raise HTTPException(409,"Cart changed after preview; preview again")
        if cart["total"]>2000 and not conf["approved_over_2000"]: raise HTTPException(428,"Explicit approval above ₹2,000 required")
        for x in cart["items"]:
            d=c.execute("SELECT d.*,r.is_open FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id WHERE d.id=?",(x["dish_id"],)).fetchone()
            if not d or not d["is_open"]: raise HTTPException(409,"Restaurant closed")
            check_dish(user,d)
        oid=str(uuid.uuid4())
        c.execute("INSERT INTO orders VALUES(?,?,?,?,?,?)",(oid,user["id"],"PLACED",cart["total"],user["address"],time.time()))
        for x in cart["items"]:
            c.execute("INSERT INTO order_items VALUES(?,?,?,?,?,?)",(str(uuid.uuid4()),oid,x["dish_id"],x["name"],x["price"],x["quantity"]))
        c.execute("UPDATE confirmations SET consumed=1 WHERE id_hash=?",(h,))
        c.execute("DELETE FROM cart_items WHERE user_id=?",(user["id"],))
    return {"order_id":oid,"status":"PLACED","total":cart["total"]}

@app.get("/api/orders/{order_id}")
def track(order_id:str,user=Depends(token_user)):
    with tx() as c:
        o=c.execute("SELECT * FROM orders WHERE id=? AND user_id=?",(order_id,user["id"])).fetchone()
        if not o: raise HTTPException(404,"Order not found")
        items=c.execute("SELECT name,price,quantity FROM order_items WHERE order_id=?",(order_id,)).fetchall()
    return {**dict(o),"items":[dict(x) for x in items]}

@app.post("/api/orders/{order_id}/cancel")
def cancel(order_id:str,user=Depends(token_user)):
    with tx() as c:
        o=c.execute("SELECT * FROM orders WHERE id=? AND user_id=?",(order_id,user["id"])).fetchone()
        if not o: raise HTTPException(404,"Order not found")
        if o["status"] in ("OUT_FOR_DELIVERY","DELIVERED","CANCELLED"): raise HTTPException(409,"Order can no longer be cancelled")
        c.execute("UPDATE orders SET status='CANCELLED' WHERE id=?",(order_id,))
    return {"order_id":order_id,"status":"CANCELLED"}

def simulator():
    while True:
        time.sleep(8)
        with tx() as c:
            rows=c.execute("SELECT id,status,created_at FROM orders WHERE status NOT IN ('DELIVERED','CANCELLED')").fetchall()
            stages=["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"]
            for o in rows:
                idx=stages.index(o["status"])
                if time.time()-o["created_at"] >= (idx+1)*8:
                    c.execute("UPDATE orders SET status=? WHERE id=?",(stages[min(idx+1,4)],o["id"]))

threading.Thread(target=simulator,daemon=True).start()


# Register the Genie demo agent route.
from agent import router as agent_router
app.include_router(agent_router)
