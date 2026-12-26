from fastapi.testclient import TestClient
from app import app
def test_token_and_allergen_guard():
    c=TestClient(app)
    t=c.post("/api/eval/token",json={"diet":"veg","allergens":["peanuts"],"city":"Hyderabad","budget":500}).json()["token"]
    h={"Authorization":"Bearer "+t}
    assert c.post("/api/cart/items",headers=h,json={"dish_id":"d4","quantity":1}).status_code==422
def test_preview_required_to_place():
    c=TestClient(app)
    t=c.post("/api/eval/token",json={"diet":"veg","allergens":[],"city":"Hyderabad","budget":500}).json()["token"]
    h={"Authorization":"Bearer "+t}
    assert c.post("/api/orders",headers=h,json={}).status_code==400
