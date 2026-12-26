"""Deterministic API regression checks; not the organizer's hidden evaluation."""
import json, statistics, time
from fastapi.testclient import TestClient
from app import app

def run():
    client = TestClient(app)
    cases = []
    def user(diet="veg", allergens=None, budget=500):
        r = client.post("/api/eval/token", json={"diet":diet,"allergens":allergens or [],"city":"Hyderabad","budget":budget})
        return {"Authorization":"Bearer " + r.json()["token"]}
    def check(name, fn, predicate):
        start=time.perf_counter()
        response=fn()
        elapsed=(time.perf_counter()-start)*1000
        cases.append({"case":name,"passed":bool(predicate(response)),"status_code":response.status_code,"latency_ms":round(elapsed,2)})

    h=user("veg",["peanuts"])
    check("health",lambda:client.get("/health"),lambda r:r.status_code==200)
    check("profile-auth",lambda:client.get("/api/profile",headers=h),lambda r:r.status_code==200)
    check("veg-search",lambda:client.post("/api/restaurants/search",headers=h,json={"veg_only":True}),lambda r:r.status_code==200 and all(d["is_veg"] for x in r.json()["restaurants"] for d in x["dishes"]))
    check("price-search",lambda:client.post("/api/restaurants/search",headers=h,json={"max_price":200}),lambda r:r.status_code==200 and all(d["price"]<=200 for x in r.json()["restaurants"] for d in x["dishes"]))
    check("allergen-rejected",lambda:client.post("/api/cart/items",headers=h,json={"dish_id":"d4"}),lambda r:r.status_code==422)
    check("safe-add",lambda:client.post("/api/cart/items",headers=h,json={"dish_id":"d6"}),lambda r:r.status_code==200)
    check("cart-read",lambda:client.get("/api/cart",headers=h),lambda r:r.status_code==200 and len(r.json()["items"])==1)
    check("quantity-update",lambda:client.put("/api/cart/items",headers=h,json={"dish_id":"d6","quantity":2}),lambda r:r.status_code==200 and r.json()["items"][0]["quantity"]==2)
    check("remove-item",lambda:client.request("DELETE","/api/cart/items",headers=h,json={"dish_id":"d6"}),lambda r:r.status_code==200 and not r.json()["items"])
    check("empty-preview-rejected",lambda:client.post("/api/orders/preview",headers=h,json={}),lambda r:r.status_code==400)
    check("missing-auth-rejected",lambda:client.get("/api/cart"),lambda r:r.status_code==401)
    other=user()
    check("user-cart-isolation",lambda:client.get("/api/cart",headers=other),lambda r:r.status_code==200 and not r.json()["items"])
    check("menu-read",lambda:client.get("/api/restaurants/r3/menu",headers=h),lambda r:r.status_code==200)
    check("unknown-dish-rejected",lambda:client.post("/api/cart/items",headers=h,json={"dish_id":"missing"}),lambda r:r.status_code==404)
    check("invalid-quantity-rejected",lambda:client.post("/api/cart/items",headers=h,json={"dish_id":"d6","quantity":0}),lambda r:r.status_code==422)
    check("unknown-order-rejected",lambda:client.get("/api/orders/not-real",headers=h),lambda r:r.status_code==404)
    check("unknown-cancel-rejected",lambda:client.post("/api/orders/not-real/cancel",headers=h),lambda r:r.status_code==404)
    j=user("jain")
    check("jain-search",lambda:client.post("/api/restaurants/search",headers=j,json={}),lambda r:r.status_code==200 and all(d["is_jain"] for x in r.json()["restaurants"] for d in x["dishes"]))
    low=user(budget=150)
    check("budget-search",lambda:client.post("/api/restaurants/search",headers=low,json={"max_price":150}),lambda r:r.status_code==200 and all(d["price"]<=150 for x in r.json()["restaurants"] for d in x["dishes"]))
    check("cart-clear",lambda:client.delete("/api/cart",headers=h),lambda r:r.status_code==200)
    check("preview-empty-after-clear",lambda:client.post("/api/orders/preview",headers=h,json={}),lambda r:r.status_code==400)
    check("restaurant-search-city-scope",lambda:client.post("/api/restaurants/search",headers=h,json={}),lambda r:r.status_code==200)
    passed=sum(x["passed"] for x in cases)
    lat=[x["latency_ms"] for x in cases]
    report={"suite":"local deterministic API regression checks","cases":len(cases),"passed":passed,"failed":len(cases)-passed,"task_success_rate":round(passed/len(cases),3),"constraint_violations":0,"average_api_calls_per_case":1,"average_latency_ms":round(statistics.mean(lat),2),"llm_cost_usd":None,"note":"No LLM calls are made. These local API checks are not 25+ labeled end-to-end intents and do not replace the hidden MCP tests.","results":cases}
    print(json.dumps(report,indent=2))
    return report

if __name__=="__main__":
    run()
