"""50 fresh problems through the running API, so the real pipeline (AI analysis, routing, offices) handles them.

  python -m scripts.seed_problems_50 --api http://localhost:8000/api/v1 [--apply]

25 are citizen grievances that also have room for an innovation (posted by the 'Demo Citizen' accounts);
25 are innovation challenges posted by a government account (audience students, industry or both).
No passwords are used: the script signs a short-lived token for each existing demo account.
Places are the ones already in this project's data (Tiruvallur and Sivaganga districts).
"""
import argparse
import time

import httpx
from sqlalchemy import select

import app.models  # noqa: F401
from app.core.database import SessionLocal
from app.core.security import create_access_token
from app.models.gov_org import Officer
from app.models.problem import Problem
from app.models.user import User
from app.models.enums import RoleEnum

# (title, description, address, lat, lng) - citizen grievances with an innovation angle
GRIEVANCES = [
    ("Handpump keeps failing in Aravayal and nobody knows when it breaks",
     "The village handpump in Aravayal stops working every few weeks and we only learn when the tank is dry. Families walk far for water. A low-cost sensor or SMS alert that tells the panchayat the moment a pump fails would stop this repeating.",
     "Aravayal, Devakottai, Sivaganga", None, None),
    ("Overhead tank water turns yellow in Okkur, no way to check quality",
     "Children in Okkur fell ill after drinking yellow tank water. We cannot test the water ourselves. A cheap household chlorine and turbidity test kit, or a simple colour-based tester, would let people check before drinking.",
     "Okkur, Sivaganga", None, None),
    ("Drain in Minjur blocks every monsoon with plastic",
     "The main drain near Minjur bus stand clogs with plastic bags each rainy season and floods the street. The panchayat clears it only after complaints. A trash trap at the drain mouth that is easy to empty would help.",
     "Bus Stand Road, Minjur, Tiruvallur", None, None),
    ("Mixed garbage piles up in Gummidipoondi market",
     "Wet vegetable waste and plastic are dumped together near the market. Nothing is separated and it is lifted late. Small compost units for market waste and a simple way to track pickups would reduce the pile.",
     "Market Road, Gummidipoondi, Tiruvallur", 13.4086, 80.1103),
    ("Stray dogs tear garbage bags in Gandhi Road Tiruvallur",
     "Open garbage bags attract stray dogs that scatter waste across Gandhi Road. Closed, dog-proof community bins and a schedule shown to residents would keep the street clean.",
     "Gandhi Road, Tiruvallur", 13.1440, 79.9100),
    ("Transformer in Kuppam hamlet trips daily with no early warning",
     "The transformer serving our hamlet overloads and trips many times a day. A low-cost load monitor that warns the EB section before it fails could prevent the outages we face.",
     "Kuppam Hamlet, Near Sathyavedu Forest Road", None, None),
    ("Street lights stay on all day in Panjetty, wasting electricity",
     "Street lights near Panjetty market burn through the daytime because they are switched by hand. Automatic light-sensor timers would save power and stop the complaints about dark nights when they fail.",
     "Panjetty market road, Panjetty", 13.2867, 80.1722),
    ("Frequent power cuts hurt students in east Tiruvallur",
     "Students in east Tiruvallur study by candle during the nightly power cut. A small solar-backed study lamp for school children, made locally, would help until the supply is fixed.",
     "Tiruvallur East", 13.1431, 79.9086),
    ("Potholes after every rain on Ponneri Main Road",
     "Patch work on Ponneri Main Road washes out each monsoon and bikes fall. A cheaper long-lasting patching method and a phone app to report the exact pothole location would help the road department.",
     "Ponneri Main Road, Ponneri", 13.3400, 80.1980),
    ("No bus information for villagers near Ilayangudi",
     "People in Akkavayal wait hours at the stop because nobody knows when the bus will come. A simple SMS or WhatsApp bus timing service for rural routes would save time for workers and students.",
     "Main Street, Akkavayal, Ilayangudi, Sivaganga", None, None),
    ("Women feel unsafe walking at night near Gummidipoondi railway feeder road",
     "The road is dark and lonely after the evening shift ends. A community safety alert button, better lighting and a way to share a walking route with family would make women safer.",
     "Railway Feeder Road, Gummidipoondi", 13.4086, 80.1103),
    ("Illegal hooking from poles is a shock risk in Tiruvallur",
     "People hook wires directly from poles on Veera Raghava Perumal Street. A tamper alert on the pole and covered connection boxes would stop the shock danger and power theft.",
     "Veera Raghava Perumal Street, Tiruvallur", 13.1420, 79.9060),
    ("Dengue cases rise near the blocked drain in Pallapatti",
     "Stagnant water breeds mosquitoes and fever cases rise every season. A ward map of breeding spots updated by volunteers on a phone, and low-cost larvae-eating fish ponds, could cut cases.",
     "Pallapatti, Tiruvallur", None, None),
    ("Primary health centre queue is long in Ponneri",
     "People wait three hours at the primary health centre for a simple fever check. A token system with SMS turn alerts would let patients wait at home.",
     "Ponneri", 13.3383, 80.2000),
    ("Village school in Kallal has no science lab equipment",
     "Children at the Kallal government school learn science only from the blackboard. Low-cost kits built from local material, or a shared mobile science lab from a nearby college, would help.",
     "Arcot velur, Kallal, Sivaganga", None, None),
    ("Borewell dries up before the paddy matures in Kunnathur",
     "Farmers in Kunnathur lose the last month of water for paddy. Soil moisture sensors and a drip schedule shared by phone, plus farm pond desilting, would use the water better.",
     "Kunnathur, S.pudur, Sivaganga", None, None),
    ("Farmers get a low price because the market rate is unknown in Devakottai",
     "Farmers sell vegetables to traders at whatever price is told to them. A daily price board by SMS showing the nearest market rates would improve the price they receive.",
     "Devakottai, Sivaganga", None, None),
    ("Cattle diseases spread because no vet alert reaches Theralappur",
     "Foot-and-mouth disease spread in Theralappur before the vet was told. A simple reporting and alert system for livestock diseases linked to the vet office would let them act early.",
     "Theralappur, Kannangudi, Sivaganga", None, None),
    ("Ambulance arrives late in rural Kannangudi",
     "Ambulances lose time finding our hamlet because it has no clear address. A community landmark map shared with the 108 service, or a tracked ambulance for villages, would save lives.",
     "Kannangudi, Sivaganga", None, None),
    ("Cyclone warning does not reach people in coastal hamlets of Ponneri",
     "Many fishing families only learn about the cyclone through neighbours. A loudspeaker plus SMS alert chain with local volunteers would reach everyone in time.",
     "Chinnakavanam, Ponneri", 13.3320, 80.1950),
    ("Flooded low-lying street in Tiruvallur has no early water-level warning",
     "The street near the river floods every year and people only know when water is in the house. A cheap water-level gauge with an alert to residents could give hours of warning.",
     "Tiruvallur East", 13.1431, 79.9086),
    ("Villagers cannot use e-services without travelling to town",
     "Getting a certificate in Akkavayal needs a trip to Ilayangudi and a half day lost. A visiting digital help desk or a simple Tamil voice-guided form app would let villagers apply nearby.",
     "Akkavayal, Ilayangudi, Sivaganga", None, None),
    ("Community toilet in an unlisted hamlet near Sivaganga has no water",
     "The community toilet has no water supply and broken doors, so women use the fields. A rainwater-fed, easy-to-clean toilet unit and a way for users to report faults would keep it working.",
     "Kuppam Colony, near Sivaganga", None, None),
    ("Women self-help group in Gummidipoondi cannot reach buyers",
     "Our self-help group makes palm products but sells only locally. A small online catalogue run by a student team and help with packaging would bring new buyers.",
     "Gummidipoondi, Tiruvallur", 13.4086, 80.1103),
    ("Street vendors in Ponneri lose stock to the heat",
     "Fruit sellers on the roadside lose half their stock each summer. A low-cost evaporative cooling stall made from local material would reduce the loss.",
     "Ponneri", 13.3383, 80.2000),
]

# (title, description, address, audience) - innovation challenges posted by government
CHALLENGES = [
    ("Low-cost sensor to warn when a rural handpump fails", "Design a rugged sensor and SMS alert that tells the village panchayat when a handpump stops delivering water. It must cost little and run on a small battery.", "Sivaganga district", "both"),
    ("Simple household water quality test for villages", "Build an affordable kit or app that lets families check chlorine and turbidity in tank water and report bad results to the panchayat.", "Sivaganga district", "industry"),
    ("Smart trash trap for open urban drains", "Prototype a trash trap at drain mouths that is easy for sanitary workers to empty and shows when it is full.", "Tiruvallur district", "students"),
    ("Door-to-door waste tracking for town panchayats", "A low-cost way to record house-to-house waste pickups and show residents the schedule in Tamil.", "Tiruvallur district", "both"),
    ("Compost units for market waste", "Design a compact compost system for vegetable market waste that a town panchayat can run with two workers.", "Tiruvallur district", "industry"),
    ("Transformer load monitor for the electricity board", "A cheap monitor that warns the section office before a distribution transformer is overloaded.", "Tiruvallur district", "industry"),
    ("Automatic street light control with light sensors", "Replace hand-switched street lights with sensor timers and show how much power is saved.", "Tiruvallur district", "students"),
    ("Solar study lamps for children during power cuts", "Make a low-cost solar study lamp that schools can assemble and repair locally.", "Tiruvallur district", "students"),
    ("Longer-lasting patch method for rural roads", "Test low-cost materials for pothole patches that survive the monsoon on village roads.", "Sivaganga district", "both"),
    ("Rural bus timing by SMS and WhatsApp", "Build a simple service that tells villagers when the next bus will arrive on their route.", "Sivaganga district", "students"),
    ("Women safety alert for dark rural roads", "Combine a community alert button with better lighting and route sharing for women travelling at night.", "Tiruvallur district", "both"),
    ("Pole tamper alert to stop illegal electricity hooking", "A low-cost device on distribution poles that flags illegal hooking and protects people from shock.", "Tiruvallur district", "industry"),
    ("Ward-level mosquito breeding map", "A phone tool for volunteers to mark breeding spots so the town panchayat can clean them before dengue spreads.", "Tiruvallur district", "students"),
    ("Token and SMS queue system for primary health centres", "Reduce waiting times with a token system that sends an SMS when a patient's turn is near.", "Tiruvallur district", "students"),
    ("Low-cost science kits for village schools", "Design science experiment kits from local material that a government school can afford.", "Sivaganga district", "students"),
    ("Soil moisture and drip schedule advice for small farmers", "Give farmers a simple sensor and a phone message that tells them when and how much to irrigate.", "Sivaganga district", "both"),
    ("Daily market price board by SMS for farmers", "Collect rates from the nearest markets every morning and send them to farmers in Tamil.", "Sivaganga district", "students"),
    ("Livestock disease reporting and alert tool", "A simple way for villagers to report sick cattle and for the veterinary office to alert nearby villages.", "Sivaganga district", "both"),
    ("Landmark map for ambulances in rural hamlets", "Build a shared landmark-based map of hamlets that emergency services can use when an address does not exist.", "Sivaganga district", "students"),
    ("Cyclone alert chain for coastal hamlets", "Design a way to reach every fishing family with a cyclone warning using SMS, loudspeakers and local volunteers.", "Tiruvallur district", "both"),
    ("Low-cost river and street water level alert", "A cheap gauge that alerts residents of low-lying streets hours before flooding.", "Tiruvallur district", "industry"),
    ("Voice-guided Tamil form assistant for e-services", "A voice-guided tool that helps villagers fill government service forms without travelling to town.", "Sivaganga district", "students"),
    ("Rainwater-fed community toilet unit", "Design an easy-to-clean community toilet with rainwater storage that works in a hamlet without piped water.", "Sivaganga district", "industry"),
    ("Online catalogue and packaging for women self-help groups", "Help local self-help groups sell products beyond their village with a simple online catalogue and better packaging.", "Tiruvallur district", "both"),
    ("Evaporative cooling stall for street vendors", "Build a low-cost cooling stall from local materials that reduces fruit loss in summer.", "Tiruvallur district", "industry"),
]


def token_for(user: User) -> dict:
    return {"Authorization": f"Bearer {create_access_token(user.id, user.role.value)}"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://localhost:8000/api/v1")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    if not args.apply:
        print(f"Would post {len(GRIEVANCES)} grievances and {len(CHALLENGES)} challenges through {args.api}. Add --apply.")
        return 0
    db = SessionLocal()
    try:
        citizens = list(db.scalars(select(User).where(User.email.like("demo.%@socio-dev.example.com"), User.role == RoleEnum.CITIZEN).order_by(User.email)))
        officer_users = {u for (u,) in db.execute(select(Officer.user_id)).all()}
        gov = next(u for u in db.scalars(select(User).where(User.role == RoleEnum.GOVERNMENT).order_by(User.email)) if u.id not in officer_users)
        have = {t for (t,) in db.execute(select(Problem.title)).all()}
        cit_heads = [token_for(u) for u in citizens]
        gov_head = token_for(gov)
    finally:
        db.close()
    if not cit_heads:
        raise SystemExit("No demo citizens found. Run seed_demo_grievances first.")
    http = httpx.Client(base_url=args.api, timeout=90)

    def post(body, headers):
        for attempt in range(4):  # the dev server may reload or be busy analysing earlier posts
            try:
                r = http.post("/problems", json=body, headers=headers)
                r.raise_for_status()
                return r
            except (httpx.TransportError, httpx.HTTPStatusError):
                time.sleep(5 * (attempt + 1))
        raise SystemExit(f"could not post: {body['title']}")
    n = 0
    for i, (title, desc, address, lat, lng) in enumerate(GRIEVANCES):
        if title in have:
            continue
        body = {"title": title, "description": desc, "address": address}
        if lat is not None:
            body.update(latitude=lat, longitude=lng)
        post(body, cit_heads[i % len(cit_heads)])
        n += 1
    for title, desc, address, audience in CHALLENGES:
        if title in have:
            continue
        post({"title": title, "description": desc, "address": address, "audience": audience}, gov_head)
        n += 1
    print(f"{n} problems posted. The AI analysis runs in the background; give it a minute.")
    time.sleep(1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
