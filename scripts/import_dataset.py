import csv, json, sqlite3, sys, uuid, os
DB=os.getenv("TWIGGY_DB","backend/twiggy.db")
path=sys.argv[1]
if path.lower().endswith(".json"):
    data=json.load(open(path,encoding="utf-8"))
else:
    grouped={}
    with open(path,encoding="utf-8-sig",newline="") as f:
        for row in csv.DictReader(f):
            key=row["restaurant_name"]
            grouped.setdefault(key,{"name":key,"city":row["city"],"cuisine":row.get("cuisine",""),"is_open":row.get("is_open","true").lower()=="true","latitude":float(row.get("latitude") or 0),"longitude":float(row.get("longitude") or 0),"dishes":[]})
            grouped[key]["dishes"].append({"name":row["dish_name"],"description":row.get("description",""),"price":float(row["price"]),"is_veg":row["is_veg"].lower()=="true","is_jain":row.get("is_jain","false").lower()=="true","spice_level":int(row.get("spice_level") or 1),"allergens":[x.strip() for x in row.get("allergens","").split(",") if x.strip()],"prep_time":int(row.get("prep_time") or 15),"rating":float(row.get("rating") or 0)})
    data=list(grouped.values())
con=sqlite3.connect(DB);con.execute("PRAGMA foreign_keys=ON")
for r in data:
    rid=str(uuid.uuid4())
    con.execute("INSERT INTO restaurants VALUES(?,?,?,?,?,?,?,?,?)",(rid,r["name"],r["city"],r.get("cuisine",""),r.get("description",""),int(r.get("is_open",True)),r.get("latitude"),r.get("longitude"),r.get("rating",0)))
    for d in r.get("dishes",[]):
        con.execute("INSERT INTO dishes VALUES(?,?,?,?,?,?,?,?,?,?,?,1)",(str(uuid.uuid4()),rid,d["name"],d.get("description",""),float(d["price"]),int(d["is_veg"]),int(d.get("is_jain",False)),int(d.get("spice_level",1)),json.dumps(d.get("allergens",[])),int(d.get("prep_time",15)),float(d.get("rating",0))))
con.commit();con.close()
print(f"Imported {len(data)} restaurants from {path}")
