import os, httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from mcp.server.fastmcp import FastMCP, Context
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

BACKEND=os.getenv("BACKEND_URL","http://localhost:8000")
mcp=FastMCP("Twiggy Genie", stateless_http=True, json_response=True)

async def api(ctx: Context, method: str, path: str, payload=None):
    headers={}
    try:
        req=ctx.request_context.request
        auth=req.headers.get("authorization","")
        if not auth.startswith("Bearer "): raise ValueError("Bearer token required")
        headers["Authorization"]=auth
    except AttributeError:
        raise ValueError("Unable to read authenticated MCP request context")
    async with httpx.AsyncClient(base_url=BACKEND,timeout=20) as client:
        r=await client.request(method,path,json=payload,headers=headers)
        if r.status_code>=400: raise ValueError(f"Commerce API {r.status_code}: {r.text}")
        return r.json()

@mcp.tool()
async def search_restaurants(query: str="", cuisine: str|None=None, veg_only: bool|None=None,
                             max_price: float|None=None, min_rating: float=0, max_eta: int|None=None,
                             ctx: Context=None) -> dict:
    """Search open restaurants and eligible dishes in the user's city/profile."""
    return await api(ctx,"POST","/api/restaurants/search",{"query":query,"cuisine":cuisine,"veg_only":veg_only,"max_price":max_price,"min_rating":min_rating,"max_eta":max_eta})

@mcp.tool()
async def get_menu(restaurant_id: str, ctx: Context) -> dict:
    """Get a restaurant menu, filtered against the user's diet and allergens."""
    return await api(ctx,"GET",f"/api/restaurants/{restaurant_id}/menu")

@mcp.tool()
async def add_to_cart(dish_id: str, quantity: int=1, ctx: Context=None) -> dict:
    """Add a dish. Commerce API rechecks diet, allergens and restaurant availability."""
    return await api(ctx,"POST","/api/cart/items",{"dish_id":dish_id,"quantity":quantity})

@mcp.tool()
async def view_cart(ctx: Context) -> dict:
    """View the authenticated user's cart."""
    return await api(ctx,"GET","/api/cart")

@mcp.tool()
async def update_cart_quantity(dish_id: str, quantity: int, ctx: Context=None) -> dict:
    """Set the quantity of a dish already in the authenticated user's cart."""
    return await api(ctx,"PUT","/api/cart/items",{"dish_id":dish_id,"quantity":quantity})

@mcp.tool()
async def remove_from_cart(dish_id: str, ctx: Context=None) -> dict:
    """Remove one dish from the authenticated user's cart."""
    return await api(ctx,"DELETE","/api/cart/items",{"dish_id":dish_id})

@mcp.tool()
async def preview_order(address: str|None=None, approve_over_2000: bool=False, ctx: Context=None) -> dict:
    """Create an expiring, user-bound confirmation ID. Show the returned cart and wait for user approval."""
    return await api(ctx,"POST","/api/orders/preview",{"address":address,"approve_over_2000":approve_over_2000})

@mcp.tool()
async def place_order(confirmation_id: str, ctx: Context) -> dict:
    """Place only the exact cart previewed with a valid, unexpired, unused confirmation ID."""
    return await api(ctx,"POST","/api/orders",{"confirmation_id":confirmation_id})

@mcp.tool()
async def track_order(order_id: str, ctx: Context) -> dict:
    """Track an order belonging to the authenticated user."""
    return await api(ctx,"GET",f"/api/orders/{order_id}")

@mcp.tool()
async def cancel_order(order_id: str, ctx: Context) -> dict:
    """Cancel an order if it has not gone out for delivery."""
    return await api(ctx,"POST",f"/api/orders/{order_id}/cancel")

# FastMCP's ASGI app is mounted at /mcp. Middleware protects every MCP request.
mcp_app=mcp.streamable_http_app()
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    async with mcp.session_manager.run():
        yield

app = FastAPI(
    title="Twiggy MCP Gateway",
    lifespan=lifespan
)
class BearerCheck(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.url.path.startswith("/mcp"):
            auth=request.headers.get("authorization","")
            if not auth.startswith("Bearer "):
                return JSONResponse({"error":"Bearer token required"},status_code=401)
            async with httpx.AsyncClient() as client:
                try:
                    check=await client.get(BACKEND+"/api/profile",headers={"Authorization":auth},timeout=5)
                    if check.status_code!=200: return JSONResponse({"error":"Invalid bearer token"},status_code=401)
                except Exception:
                    return JSONResponse({"error":"Commerce API unavailable"},status_code=503)
        return await call_next(request)
app.add_middleware(BearerCheck)
app.mount("/",mcp_app)
