"""Demo data: 3 citizens and 10 realistic complaints, submitted through the running API so the
real pipeline (AI analysis, location matching, office and officer assignment) does the work.

  python -m scripts.seed_demo_grievances --api http://localhost:8000/api/v1 [--apply]

Citizens are named 'Demo Citizen ...' with @socio-dev.example.com addresses. Their logins go to demo_accounts.csv (git-ignored); nothing is printed.
Safe to re-run: citizens that exist are reused and problems with the same title are not posted twice.
"""
import argparse
import csv
import secrets
import time
from pathlib import Path

import httpx
from sqlalchemy import select

import app.models  # noqa: F401
from app.core.database import SessionLocal
from app.models.problem import Problem
from app.models.user import User

CITIZENS = [
    ("Demo Citizen Priya", "demo.priya@socio-dev.example.com"),
    ("Demo Citizen Karthik", "demo.karthik@socio-dev.example.com"),
    ("Demo Citizen Meena", "demo.meena@socio-dev.example.com"),
]
# (citizen index, title, description, address, lat, lng)
PROBLEMS = [
    (0, "Transformer sparking and power cut in Ponneri",
     "The transformer near the bus stand on Nethaji Street has been sparking since last night and the whole street has had no electricity for 14 hours. Elderly residents and school children are affected. Please send the EB crew urgently.",
     "Nethaji Street, Ponneri", 13.3383, 80.2000),
    (0, "Street light poles hanging low wires near Panjetty",
     "Overhead electric wires are hanging very low between two poles near the Panjetty market. Vehicles brush against them and it is dangerous during rain. The electricity board has to fix the poles and wires.",
     "Panjetty market road, Panjetty", 13.2867, 80.1722),
    (1, "Repeated voltage fluctuation damaging appliances in Gummidipoondi",
     "For the past two weeks the voltage in our colony goes up and down every evening. Two fans and a refrigerator have burnt. The EB office has not responded to our phone complaints. Many families in the colony face the same electricity problem.",
     "Railway Feeder Road, Gummidipoondi", 13.4086, 80.1103),
    (1, "Power outage every night in Tiruvallur east",
     "There is a power cut from 10 pm to 2 am every night in our area of east Tiruvallur. Small shops and students preparing for exams are suffering. The electricity supply has to be made regular and the cause of the outage told to us.",
     "Tiruvallur East", 13.1431, 79.9086),
    (2, "Electric meter burnt and no supply for three days, Ponneri",
     "The electricity meter box at our house burnt out during the storm and there has been no power supply for three days. We reported it at the EB section office but nobody has come to replace the meter or the service wire.",
     "Chinnakavanam, Ponneri", 13.3320, 80.1950),
    (2, "Fallen electric pole after cyclone blocking the road",
     "An electric pole fell across the road after the cyclone and the live wire is lying on the ground near the school. This is a serious danger to life. Power to the area is also off. The EB must cut the line and erect a new pole immediately.",
     "Near Government School, Gummidipoondi", 13.4050, 80.1150),
    (0, "Open sewage overflow near the market",
     "Sewage from the drain is overflowing onto the road near the market every morning. Mosquitoes are breeding and there is a terrible smell. The drainage and sanitation need cleaning and a permanent repair of the sewer line.",
     "Market Street, Ponneri", 13.3390, 80.2010),
    (1, "Garbage not collected for two weeks",
     "Garbage has not been collected from our street for two weeks. Waste is piling up near the corner and stray dogs spread it everywhere. We need regular door to door waste collection and clearing of the dump.",
     "Gandhi Road, Tiruvallur", 13.1440, 79.9100),
    (0, "Street lights off for a month and illegal wire hooking in Tiruvallur",
     "All street lights on our lane have been off for a month and some people hook electricity wires directly from the pole. It is unsafe at night and a risk of electric shock. The electricity board should restore the street lights and remove the illegal connections.",
     "Veera Raghava Perumal Street, Tiruvallur", 13.1420, 79.9060),
    (2, "Potholes on the main road causing accidents",
     "The main road has deep potholes after the rains. Two bike riders fell this week. Buses are slowing down and the road needs to be resurfaced urgently for the safety of commuters.",
     "Ponneri Main Road, Ponneri", 13.3400, 80.1980),
    (1, "Transformer overloaded in unknown hamlet, power trips often",
     "The transformer in our hamlet trips whenever more than a few houses use fans or motors. Electricity goes off dozens of times a day. We are far from any town and the EB staff do not visit.",
     "Kuppam Hamlet, Near Sathyavedu Forest Road", None, None),
]

# Local-body complaints: typed village / town names from the panchayat trees (Sivaganga villages, Tiruvallur town panchayats).
PANCHAYAT_PROBLEMS = [
    (0, "No drinking water for a week in Aravayal",
     "The village hand pump and the overhead tank in Aravayal have not supplied drinking water for a week. Families walk two kilometres to fetch water and elderly people are suffering. The panchayat has been told twice but nothing has been done.",
     "Aravayal, Devakottai, Sivaganga", None, None),
    (1, "Drainage overflow on the main street of Akkavayal",
     "Dirty drain water is overflowing onto the main street of Akkavayal and entering houses after every rain. Mosquitoes are spreading and children are falling ill. The drain needs desilting and repair by the village panchayat.",
     "Main Street, Akkavayal, Ilayangudi, Sivaganga", None, None),
    (2, "Village road full of potholes in Arcot velur",
     "The road connecting Arcot velur to the highway has deep potholes and loose gravel. School buses and ambulances struggle to pass and two farmers fell from their bikes this week. The panchayat road needs to be relaid.",
     "Arcot velur, Kallal, Sivaganga", None, None),
    (0, "Garbage not cleared for ten days in Theralappur",
     "Waste has not been collected in Theralappur for ten days. Garbage is piling up beside the temple tank and burning plastic is making breathing hard. We ask the panchayat to resume daily solid waste collection.",
     "Theralappur, Kannangudi, Sivaganga", None, None),
    (1, "Contaminated drinking water making children sick in Okkur",
     "The piped water in Okkur has turned yellow and smells of sewage. Many children have stomach infection and diarrhoea. The overhead tank has not been cleaned for months and the chlorination is not done.",
     "Okkur, Sivaganga", None, None),
    (2, "Borewell dried up, farmers have no irrigation water in Kunnathur",
     "The common borewell used by Kunnathur farmers has dried up and the paddy seedlings are wilting. We request the panchayat and block office to desilt the farm pond and install a new borewell on priority.",
     "Kunnathur, S.pudur, Sivaganga", None, None),
    (0, "Blocked drain and mosquito breeding in Minjur town panchayat",
     "The main drain near Minjur bus stand is blocked with plastic and silt. Stagnant water breeds mosquitoes and the whole ward smells. The town panchayat must clean the drain before dengue cases rise.",
     "Bus Stand Road, Minjur, Tiruvallur", None, None),
    (1, "Water pipeline leak wasting drinking water in Pallapatti",
     "A drinking water pipeline has been leaking for three weeks on the street in Pallapatti. Water is flowing onto the road while our houses get only an hour of supply a day. The town panchayat has to repair the pipe.",
     "Pallapatti, Tiruvallur", None, None),
    (2, "Street garbage and stray dogs in Gummidipoondi town panchayat",
     "Garbage is thrown on the roadside near the market in Gummidipoondi and not lifted for days. Stray dogs tear the bags and the lane is unsafe for children. We need regular conservancy work from the town panchayat.",
     "Market Road, Gummidipoondi, Tiruvallur", None, None),
    (0, "Public toilet in disrepair in an unlisted hamlet near Sivaganga",
     "The community toilet in our small hamlet has no water and broken doors. Women have to walk to the fields. This needs the local panchayat's attention.",
     "Kuppam Colony, near Sivaganga", None, None),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://localhost:8000/api/v1")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--set", choices=("electricity", "panchayat"), default="electricity")
    args = ap.parse_args()
    PROBLEMS_TO_POST = PANCHAYAT_PROBLEMS if args.set == "panchayat" else PROBLEMS
    if not args.apply:
        print(f"Would create {len(CITIZENS)} citizens and {len(PROBLEMS_TO_POST)} problems through {args.api}. Add --apply.")
        return 0

    out = Path(__file__).resolve().parents[1] / "demo_accounts.csv"
    known = {}
    if out.exists():
        known = {r["email"]: r["password"] for r in csv.DictReader(out.open(encoding="utf-8"))}
    http = httpx.Client(base_url=args.api, timeout=60)
    tokens = {}
    for name, email in CITIZENS:
        password = known.get(email) or secrets.token_urlsafe(9)
        r = http.post("/auth/register", json={"name": name, "email": email, "password": password, "role": "citizen"})
        if r.status_code not in (201, 409):
            raise SystemExit(f"register failed: {r.status_code} {r.text[:200]}")
        known.setdefault(email, password)
        r = http.post("/auth/login", data={"username": email, "password": known[email]})
        r.raise_for_status()
        tokens[email] = r.json()["access_token"]
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["email", "password"])
        w.writerows(known.items())

    db = SessionLocal()
    try:
        have = {t for (t,) in db.execute(select(Problem.title)).all()}
    finally:
        db.close()

    ids = []
    for who, title, desc, address, lat, lng in PROBLEMS_TO_POST:
        if title in have:
            continue
        body = {"title": title, "description": desc, "address": address}
        if lat is not None:
            body.update(latitude=lat, longitude=lng)
        email = CITIZENS[who][1]
        r = http.post("/problems", json=body, headers={"Authorization": f"Bearer {tokens[email]}"})
        r.raise_for_status()
        ids.append(r.json()["id"])
        print("posted", r.json()["id"], title[:50])
    print(f"{len(ids)} new problems posted. Waiting for analysis and routing...")
    time.sleep(1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
