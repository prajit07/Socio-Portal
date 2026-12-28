"""Seed all 28 Indian States, 8 Union Territories, all Districts (PadhAI 26 Oct 2026),
and create 1 India-level, 36 State/UT-level, and all District-level GOVERNMENT accounts.
"""
import csv
import os
import re
import sys

sys.path.append(os.path.dirname(__file__))

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.enums import RoleEnum
from app.models.jurisdiction import District, GovernmentJurisdiction, StateUT
from app.models.user import User, generate_user_id

DEFAULT_PASSWORD = "Test@1234"

# Complete 28 States + 8 UTs (Checked 26 October 2026)
INDIA_DATA = [
    # --- STATES (28) ---
    ("Andhra Pradesh", "state", [
        "Alluri Sitharama Raju", "Anakapalli", "Ananthapuramu", "Annamayya", "Bapatla",
        "Chittoor", "Dr. B.R. Ambedkar Konaseema", "East Godavari", "Eluru", "Guntur",
        "Kakinada", "Krishna", "Kurnool", "Markapuram", "Nandyal", "NTR", "Palnadu",
        "Parvathipuram Manyam", "Polavaram", "Prakasam", "Sri Potti Sriramulu Nellore",
        "Sri Sathya Sai", "Srikakulam", "Tirupati", "Visakhapatnam", "Vizianagaram",
        "West Godavari", "YSR Kadapa",
    ]),
    ("Arunachal Pradesh", "state", [
        "Anjaw", "Bichom", "Changlang", "Dibang Valley", "East Kameng", "East Siang",
        "Kamle", "Keyi Panyor", "Kra Daadi", "Kurung Kumey", "Leparada", "Lohit",
        "Longding", "Lower Dibang Valley", "Lower Siang", "Lower Subansiri", "Namsai",
        "Pakke Kessang", "Papum Pare", "Shi Yomi", "Siang", "Tawang", "Tirap",
        "Upper Siang", "Upper Subansiri", "West Kameng", "West Siang",
    ]),
    ("Assam", "state", [
        "Bajali", "Baksa", "Barpeta", "Biswanath", "Bongaigaon", "Cachar", "Charaideo",
        "Chirang", "Darrang", "Dhemaji", "Dhubri", "Dibrugarh", "Dima Hasao", "Goalpara",
        "Golaghat", "Hailakandi", "Hojai", "Jorhat", "Kamrup", "Kamrup Metropolitan",
        "Karbi Anglong", "Kokrajhar", "Lakhimpur", "Majuli", "Morigaon", "Nagaon",
        "Nalbari", "Sivasagar", "Sonitpur", "South Salmara-Mankachar", "Sribhumi",
        "Tamulpur", "Tinsukia", "Udalguri", "West Karbi Anglong",
    ]),
    ("Bihar", "state", [
        "Araria", "Arwal", "Aurangabad", "Banka", "Begusarai", "Bhagalpur", "Bhojpur",
        "Buxar", "Darbhanga", "Gaya (Gayaji)", "Gopalganj", "Jamui", "Jehanabad",
        "Kaimur (Bhabua)", "Katihar", "Khagaria", "Kishanganj", "Lakhisarai", "Madhepura",
        "Madhubani", "Munger", "Muzaffarpur", "Nalanda", "Nawada", "Pashchim Champaran",
        "Patna", "Purbi Champaran", "Purnia", "Rohtas", "Saharsa", "Samastipur", "Saran",
        "Sheikhpura", "Sheohar", "Sitamarhi", "Siwan", "Supaul", "Vaishali",
    ]),
    ("Chhattisgarh", "state", [
        "Balod", "Balodabazar-Bhatapara", "Balrampur-Ramanujganj", "Bastar", "Bemetara",
        "Bijapur", "Bilaspur", "Dakshin Bastar Dantewada", "Dhamtari", "Durg",
        "Gariyaband", "Gaurela-Pendra-Marwahi", "Janjgir-Champa", "Jashpur", "Kabeerdham",
        "Khairagarh-Chhuikhadan-Gandai", "Kondagaon", "Korba", "Korea", "Mahasamund",
        "Manendragarh-Chirmiri-Bharatpur (M C B)", "Mohla-Manpur-Ambagarh Chouki",
        "Mungeli", "Narayanpur", "Raigarh", "Raipur", "Rajnandgaon", "Sakti",
        "Sarangarh-Bilaigarh", "Sukma", "Surajpur", "Surguja", "Uttar Bastar Kanker",
    ]),
    ("Goa", "state", ["Kushavati", "North Goa", "South Goa"]),
    ("Gujarat", "state", [
        "Ahmedabad", "Amreli", "Anand", "Arvalli", "Banas Kantha", "Bharuch", "Bhavnagar",
        "Botad", "Chhotaudepur", "Dahod", "Dangs", "Devbhumi Dwarka", "Gandhinagar",
        "Gir Somnath", "Jamnagar", "Junagadh", "Kachchh", "Kheda", "Mahesana", "Mahisagar",
        "Morbi", "Narmada", "Navsari", "Panch Mahals", "Patan", "Porbandar", "Rajkot",
        "Sabar Kantha", "Surat", "Surendranagar", "Tapi", "Vadodara", "Valsad", "Vav-Tharad",
    ]),
    ("Haryana", "state", [
        "Ambala", "Bhiwani", "Charkhi Dadri", "Faridabad", "Fatehabad", "Gurugram",
        "Hansi", "Hisar", "Jhajjar", "Jind", "Kaithal", "Karnal", "Kurukshetra",
        "Mahendragarh", "Nuh", "Palwal", "Panchkula", "Panipat", "Rewari", "Rohtak",
        "Sirsa", "Sonipat", "Yamunanagar",
    ]),
    ("Himachal Pradesh", "state", [
        "Bilaspur", "Chamba", "Hamirpur", "Kangra", "Kinnaur", "Kullu",
        "Lahaul and Spiti", "Mandi", "Shimla", "Sirmaur", "Solan", "Una",
    ]),
    ("Jharkhand", "state", [
        "Bokaro", "Chatra", "Deoghar", "Dhanbad", "Dumka", "East Singhbhum", "Garhwa",
        "Giridih", "Godda", "Gumla", "Hazaribagh", "Jamtara", "Khunti", "Koderma",
        "Latehar", "Lohardaga", "Pakur", "Palamu", "Ramgarh", "Ranchi", "Sahebganj",
        "Saraikela Kharsawan", "Simdega", "West Singhbhum",
    ]),
    ("Karnataka", "state", [
        "Bagalkote", "Ballari", "Belagavi", "Bengaluru Rural", "Bengaluru South",
        "Bengaluru Urban", "Bidar", "Chamarajanagar", "Chikkaballapura", "Chikkamagaluru",
        "Chitradurga", "Dakshina Kannada", "Davanagere", "Dharwad", "Gadag", "Hassan",
        "Haveri", "Kalaburagi", "Kodagu", "Kolar", "Koppal", "Mandya", "Mysuru",
        "Raichur", "Shivamogga", "Tumakuru", "Udupi", "Uttara Kannada", "Vijayanagara",
        "Vijayapura", "Yadgir",
    ]),
    ("Kerala", "state", [
        "Alappuzha", "Ernakulam", "Idukki", "Kannur", "Kasaragod", "Kollam", "Kottayam",
        "Kozhikode", "Malappuram", "Palakkad", "Pathanamthitta", "Thiruvananthapuram",
        "Thrissur", "Wayanad",
    ]),
    ("Madhya Pradesh", "state", [
        "Agar-Malwa", "Alirajpur", "Anuppur", "Ashoknagar", "Balaghat", "Barwani", "Betul",
        "Bhind", "Bhopal", "Burhanpur", "Chhatarpur", "Chhindwara", "Damoh", "Datia",
        "Dewas", "Dhar", "Dindori", "Guna", "Gwalior", "Harda", "Indore", "Jabalpur",
        "Jhabua", "Katni", "Khandwa", "Khargone", "Maihar", "Mandla", "Mandsaur",
        "Mauganj", "Morena", "Narmadapuram", "Narsinghpur", "Neemuch", "Niwari",
        "Pandhurna", "Panna", "Raisen", "Rajgarh", "Ratlam", "Rewa", "Sagar", "Satna",
        "Sehore", "Seoni", "Shahdol", "Shajapur", "Sheopur", "Shivpuri", "Sidhi",
        "Singrauli", "Tikamgarh", "Ujjain", "Umaria", "Vidisha",
    ]),
    ("Maharashtra", "state", [
        "Ahilyanagar", "Akola", "Amravati", "Beed", "Bhandara", "Buldhana", "Chandrapur",
        "Chhatrapati Sambhajinagar", "Dharashiv", "Dhule", "Gadchiroli", "Gondia",
        "Hingoli", "Jalgaon", "Jalna", "Kolhapur", "Latur", "Mumbai City",
        "Mumbai Suburban", "Nagpur", "Nanded", "Nandurbar", "Nashik", "Palghar",
        "Parbhani", "Pune", "Raigad", "Ratnagiri", "Sangli", "Satara", "Sindhudurg",
        "Solapur", "Thane", "Wardha", "Washim", "Yavatmal",
    ]),
    ("Manipur", "state", [
        "Bishnupur", "Chandel", "Churachandpur", "Imphal East", "Imphal West", "Jiribam",
        "Kakching", "Kamjong", "Kangpokpi", "Noney", "Pherzawl", "Senapati", "Tamenglong",
        "Tengnoupal", "Thoubal", "Ukhrul",
    ]),
    ("Meghalaya", "state", [
        "East Garo Hills", "East Jaintia Hills", "East Khasi Hills",
        "Eastern West Khasi Hills", "North Garo Hills", "Ri Bhoi", "South Garo Hills",
        "South West Garo Hills", "South West Khasi Hills", "West Garo Hills",
        "West Jaintia Hills", "West Khasi Hills",
    ]),
    ("Mizoram", "state", [
        "Aizawl", "Champhai", "Hnahthial", "Khawzawl", "Kolasib", "Lawngtlai", "Lunglei",
        "Mamit", "Saitual", "Serchhip", "Siaha",
    ]),
    ("Nagaland", "state", [
        "Chumoukedima", "Dimapur", "Kiphire", "Kohima", "Longleng", "Meluri",
        "Mokokchung", "Mon", "Niuland", "Noklak", "Peren", "Phek", "Shamator",
        "Tseminyu", "Tuensang", "Wokha", "Zunheboto",
    ]),
    ("Odisha", "state", [
        "Angul (Anugola)", "Balangir", "Balasore (Baleshwar)", "Bargarh (Baragada)",
        "Bhadrak", "Boudh", "Cuttack (Kataka)", "Deogarh (Debagada)", "Dhenkanal",
        "Gajapati", "Ganjam", "Jagatsinghpur", "Jajpur", "Jharsuguda", "Kalahandi",
        "Kandhamala", "Kendrapada", "Kendujhar (Keonjhar)", "Khordha", "Koraput",
        "Malkangiri", "Mayurbhanj", "Nabarangpur", "Nayagarh", "Nuapada", "Puri",
        "Rayagada", "Sambalpur", "Subarnapur", "Sundargarh",
    ]),
    ("Punjab", "state", [
        "Amritsar", "Barnala", "Bathinda", "Faridkot", "Fatehgarh Sahib", "Fazilka",
        "Ferozepur", "Gurdaspur", "Hoshiarpur", "Jalandhar", "Kapurthala", "Ludhiana",
        "Malerkotla", "Mansa", "Moga", "Pathankot", "Patiala", "Rupnagar",
        "Sahibzada Ajit Singh Nagar", "Sangrur", "Shahid Bhagat Singh Nagar",
        "Sri Muktsar Sahib", "Tarn Taran",
    ]),
    ("Rajasthan", "state", [
        "Ajmer", "Alwar", "Balotra", "Banswara", "Baran", "Barmer", "Beawar", "Bharatpur",
        "Bhilwara", "Bikaner", "Bundi", "Chittorgarh", "Churu", "Dausa", "Deeg", "Dholpur",
        "Didwana-Kuchaman", "Dungarpur", "Ganganagar", "Hanumangarh", "Jaipur",
        "Jaisalmer", "Jalore", "Jhalawar", "Jhunjhunu", "Jodhpur", "Karauli",
        "Khairthal-Tijara", "Kota", "Kotputli-Behror", "Nagaur", "Pali", "Phalodi",
        "Pratapgarh", "Rajsamand", "Salumbar", "Sawai Madhopur", "Sikar", "Sirohi",
        "Tonk", "Udaipur",
    ]),
    ("Sikkim", "state", ["Gangtok", "Gyalshing", "Mangan", "Namchi", "Pakyong", "Soreng"]),
    ("Tamil Nadu", "state", [
        "Ariyalur", "Chengalpattu", "Chennai", "Coimbatore", "Cuddalore", "Dharmapuri",
        "Dindigul", "Erode", "Kallakurichi", "Kancheepuram", "Kanniyakumari", "Karur",
        "Krishnagiri", "Madurai", "Mayiladuthurai", "Nagapattinam", "Namakkal",
        "Perambalur", "Pudukkottai", "Ramanathapuram", "Ranipet", "Salem", "Sivaganga",
        "Tenkasi", "Thanjavur", "The Nilgiris", "Theni", "Thoothukudi", "Tiruchirappalli",
        "Tirunelveli", "Tirupathur", "Tiruppur", "Tiruvallur", "Tiruvannamalai",
        "Tiruvarur", "Vellore", "Viluppuram", "Virudhunagar",
    ]),
    ("Telangana", "state", [
        "Adilabad", "Bhadradri Kothagudem", "Hanumakonda", "Hyderabad", "Jagtial",
        "Jangaon", "Jayashankar Bhupalpally", "Jogulamba Gadwal", "Kamareddy",
        "Karimnagar", "Khammam", "Kumuram Bheem Asifabad", "Mahabubabad",
        "Mahabubnagar", "Mancherial", "Medak", "Medchal Malkajgiri", "Mulugu",
        "Nagarkurnool", "Nalgonda", "Narayanpet", "Nirmal", "Nizamabad", "Peddapalli",
        "Rajanna Sircilla", "Ranga Reddy", "Sangareddy", "Siddipet", "Suryapet",
        "Vikarabad", "Wanaparthy", "Warangal", "Yadadri Bhuvanagiri",
    ]),
    ("Tripura", "state", [
        "Dhalai", "Gomati", "Khowai", "North Tripura", "Sepahijala", "South Tripura",
        "Unakoti", "West Tripura",
    ]),
    ("Uttar Pradesh", "state", [
        "Agra", "Aligarh", "Ambedkar Nagar", "Amethi", "Amroha", "Auraiya", "Ayodhya",
        "Azamgarh", "Baghpat", "Bahraich", "Ballia", "Balrampur", "Banda", "Barabanki",
        "Bareilly", "Basti", "Bhadohi", "Bijnor", "Budaun", "Bulandshahr", "Chandauli",
        "Chitrakoot", "Deoria", "Etah", "Etawah", "Farrukhabad", "Fatehpur", "Firozabad",
        "Gautam Buddha Nagar", "Ghaziabad", "Ghazipur", "Gonda", "Gorakhpur", "Hamirpur",
        "Hapur", "Hardoi", "Hathras", "Jalaun", "Jaunpur", "Jhansi", "Kannauj",
        "Kanpur Dehat", "Kanpur Nagar", "Kasganj", "Kaushambi", "Kushinagar",
        "Lakhimpur Kheri", "Lalitpur", "Lucknow", "Maharajganj", "Mahoba", "Mainpuri",
        "Mathura", "Mau", "Meerut", "Mirzapur", "Moradabad", "Muzaffarnagar", "Pilibhit",
        "Pratapgarh", "Prayagraj", "Rae Bareli", "Rampur", "Saharanpur", "Sambhal",
        "Sant Kabir Nagar", "Shahjahanpur", "Shamli", "Shravasti", "Siddharthnagar",
        "Sitapur", "Sonbhadra", "Sultanpur", "Unnao", "Varanasi",
    ]),
    ("Uttarakhand", "state", [
        "Almora", "Bageshwar", "Chamoli", "Champawat", "Dehradun", "Haridwar",
        "Nainital", "Pauri Garhwal", "Pithoragarh", "Rudraprayag", "Tehri Garhwal",
        "Udham Singh Nagar", "Uttarkashi",
    ]),
    ("West Bengal", "state", [
        "Alipurduar", "Bankura", "Birbhum", "Cooch Behar", "Dakshin Dinajpur",
        "Darjeeling", "Hooghly", "Howrah", "Jalpaiguri", "Jhargram", "Kalimpong",
        "Kolkata", "Malda", "Murshidabad", "Nadia", "North 24 Parganas",
        "Paschim Bardhaman", "Paschim Medinipur", "Purba Bardhaman", "Purba Medinipur",
        "Purulia", "South 24 Parganas", "Uttar Dinajpur",
    ]),
    # --- UNION TERRITORIES (8) ---
    ("Andaman and Nicobar Islands", "ut", ["Nicobar", "North and Middle Andaman", "South Andaman"]),
    ("Chandigarh", "ut", ["Chandigarh"]),
    ("Dadra & Nagar Haveli / Daman & Diu", "ut", ["Dadra and Nagar Haveli", "Daman", "Diu"]),
    ("Delhi", "ut", [
        "Central", "Central North", "East", "New Delhi", "North", "North East",
        "North West", "Old Delhi", "Outer North", "South", "South East", "South West", "West",
    ]),
    ("Jammu and Kashmir", "ut", [
        "Anantnag", "Bandipora", "Baramulla", "Budgam", "Doda", "Ganderbal", "Jammu",
        "Kathua", "Kishtwar", "Kulgam", "Kupwara", "Poonch", "Pulwama", "Rajouri",
        "Ramban", "Reasi", "Samba", "Shopian", "Srinagar", "Udhampur",
    ]),
    ("Ladakh", "ut", ["Changthang", "Drass", "Kargil", "Leh", "Nubra", "Sankoo", "Sham", "Zanskar"]),
    ("Lakshadweep", "ut", ["Lakshadweep"]),
    ("Puducherry", "ut", ["Karaikal", "Puducherry"]),
]


def slugify(text: str) -> str:
    s = text.lower().strip()
    s = re.sub(r"[^a-z0-9]+", "_", s)
    return s.strip("_")


def main():
    db = SessionLocal()
    pw_hash = hash_password(DEFAULT_PASSWORD)
    csv_rows = []

    try:
        # Preload existing records for idempotent fast upserts
        existing_states = {s.code: s for s in db.query(StateUT).all()}
        existing_districts = {(d.state_id, d.code): d for d in db.query(District).all()}
        existing_users = {u.email: u for u in db.query(User).all()}
        existing_jurs = {j.user_id: j for j in db.query(GovernmentJurisdiction).all()}

        # Phase 1: States & UTs
        new_states = []
        for state_name, kind, district_list in INDIA_DATA:
            st_code = slugify(state_name)
            if st_code not in existing_states:
                st = StateUT(
                    name=state_name,
                    code=st_code,
                    kind=kind,
                    district_count=len(district_list),
                )
                new_states.append(st)
                existing_states[st_code] = st
        if new_states:
            db.add_all(new_states)
            db.flush()

        # Phase 2: Districts
        new_districts = []
        for state_name, kind, district_list in INDIA_DATA:
            st = existing_states[slugify(state_name)]
            for idx, dist_name in enumerate(district_list, start=1):
                d_code = slugify(dist_name)
                if (st.id, d_code) not in existing_districts:
                    dist = District(
                        state_id=st.id,
                        name=dist_name,
                        code=d_code,
                        number_in_state=idx,
                    )
                    new_districts.append(dist)
                    existing_districts[(st.id, d_code)] = dist
        if new_districts:
            db.add_all(new_districts)
            db.flush()

        # Phase 3: Government Users (1 India + 36 State/UT + all Districts)
        pending_jurs = []
        new_users = []

        def queue_gov_user(email: str, name: str, level: str, state_id=None, district_id=None, designation=None):
            u = existing_users.get(email)
            if not u:
                u = User(
                    id=generate_user_id(RoleEnum.GOVERNMENT),
                    name=name,
                    email=email,
                    password_hash=pw_hash,
                    role=RoleEnum.GOVERNMENT,
                    is_email_verified=True,
                )
                new_users.append(u)
                existing_users[email] = u
            if u.id not in existing_jurs:
                pending_jurs.append(
                    GovernmentJurisdiction(
                        user_id=u.id,
                        level=level,
                        state_id=state_id,
                        district_id=district_id,
                        designation=designation,
                    )
                )
                existing_jurs[u.id] = True

        # 1. India-level account
        queue_gov_user(
            email="india.gov@socioportal.in",
            name="Government of India (National Nodal)",
            level="india",
            designation="National Nodal Officer",
        )
        csv_rows.append(["india", "India", "-", "india.gov@socioportal.in", DEFAULT_PASSWORD])

        # 2. State/UT & District accounts
        for state_name, kind, district_list in INDIA_DATA:
            st_code = slugify(state_name)
            st = existing_states[st_code]
            st_email = f"state.{st_code}@socioportal.in"
            queue_gov_user(
                email=st_email,
                name=f"{state_name} State Nodal",
                level="state",
                state_id=st.id,
                designation=f"{'State' if kind == 'state' else 'UT'} Nodal Officer",
            )
            csv_rows.append([kind, state_name, "-", st_email, DEFAULT_PASSWORD])

            for dist_name in district_list:
                d_code = slugify(dist_name)
                dist = existing_districts[(st.id, d_code)]
                d_email = f"dist.{st_code}.{d_code}@socioportal.in"
                queue_gov_user(
                    email=d_email,
                    name=f"{dist_name} District Collector",
                    level="district",
                    state_id=st.id,
                    district_id=dist.id,
                    designation="District Collector / Magistrate",
                )
                csv_rows.append(["district", state_name, dist_name, d_email, DEFAULT_PASSWORD])

        if new_users:
            db.add_all(new_users)
            db.flush()

        # Phase 4: Jurisdictions
        if pending_jurs:
            db.add_all(pending_jurs)

        db.commit()

        csv_path = os.path.join(os.path.dirname(__file__), "india_gov_accounts.csv")
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["level", "state_ut", "district", "email", "password"])
            writer.writerows(csv_rows)

        print(f"Seeded {len(existing_states)} States/UTs, {len(existing_districts)} Districts, and {len(csv_rows)} Government accounts.")
        print(f"Saved full credentials list to {csv_path}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
