"""Municipal corporations of India, by state, with the district each sits in (district names as in
seed_india_gov.py). Compiled from public lists in December 2026 and NOT verified against official
gazettes: every office built from this file is stored as source "curated:urban_bodies" and
verification "unverified", so nobody mistakes it for an official record. Add or fix rows here and run
`python -m scripts.build_office_trees --apply` (the deploy migration runs it once).

A corporation entry is (name used for matching, district, zones). Zones are optional; Chennai lists
its 15 so a complaint can be forwarded to the zone office.
"""

CHENNAI_ZONES = (
    "Thiruvottiyur", "Manali", "Madhavaram", "Tondiarpet", "Royapuram", "Thiru Vi Ka Nagar", "Ambattur",
    "Anna Nagar", "Teynampet", "Kodambakkam", "Valasaravakkam", "Alandur", "Adyar", "Perungudi", "Sholinganallur",
)

CORPORATIONS: dict[str, list[tuple]] = {
    "Andhra Pradesh": [
        ("Visakhapatnam", "Visakhapatnam"), ("Vijayawada", "NTR"), ("Guntur", "Guntur"),
        ("Nellore", "Sri Potti Sriramulu Nellore"), ("Kurnool", "Kurnool"), ("Rajahmundry", "East Godavari"),
        ("Kakinada", "Kakinada"), ("Tirupati", "Tirupati"), ("Kadapa", "YSR Kadapa"), ("Anantapur", "Ananthapuramu"),
        ("Eluru", "Eluru"), ("Ongole", "Prakasam"), ("Chittoor", "Chittoor"), ("Vizianagaram", "Vizianagaram"),
        ("Machilipatnam", "Krishna"), ("Srikakulam", "Srikakulam"), ("Mangalagiri Tadepalli", "Guntur"),
    ],
    "Assam": [("Guwahati", "Kamrup Metropolitan")],
    "Bihar": [
        ("Patna", "Patna"), ("Gaya", "Gaya"), ("Bhagalpur", "Bhagalpur"), ("Muzaffarpur", "Muzaffarpur"),
        ("Darbhanga", "Darbhanga"), ("Purnia", "Purnia"), ("Bihar Sharif", "Nalanda"), ("Arrah", "Bhojpur"),
        ("Begusarai", "Begusarai"), ("Katihar", "Katihar"), ("Munger", "Munger"), ("Chhapra", "Saran"),
        ("Sasaram", "Rohtas"),
    ],
    "Chhattisgarh": [
        ("Raipur", "Raipur"), ("Bhilai", "Durg"), ("Durg", "Durg"), ("Bilaspur", "Bilaspur"), ("Korba", "Korba"),
        ("Rajnandgaon", "Rajnandgaon"), ("Jagdalpur", "Bastar"), ("Ambikapur", "Surguja"), ("Raigarh", "Raigarh"),
        ("Dhamtari", "Dhamtari"), ("Risali", "Durg"), ("Bhilai Charoda", "Durg"), ("Birgaon", "Raipur"),
    ],
    "Goa": [("Panaji", "North Goa")],
    "Gujarat": [
        ("Ahmedabad", "Ahmedabad"), ("Surat", "Surat"), ("Vadodara", "Vadodara"), ("Rajkot", "Rajkot"),
        ("Bhavnagar", "Bhavnagar"), ("Jamnagar", "Jamnagar"), ("Junagadh", "Junagadh"), ("Gandhinagar", "Gandhinagar"),
        ("Navsari", "Navsari"), ("Gandhidham", "Kachchh"), ("Morbi", "Morbi"), ("Vapi", "Valsad"), ("Anand", "Anand"),
        ("Mehsana", "Mahesana"), ("Surendranagar", "Surendranagar"), ("Porbandar", "Porbandar"), ("Nadiad", "Kheda"),
    ],
    "Haryana": [
        ("Faridabad", "Faridabad"), ("Gurugram", "Gurugram"), ("Hisar", "Hisar"), ("Rohtak", "Rohtak"),
        ("Panipat", "Panipat"), ("Karnal", "Karnal"), ("Yamunanagar", "Yamunanagar"), ("Sonipat", "Sonipat"),
        ("Ambala", "Ambala"), ("Panchkula", "Panchkula"), ("Manesar", "Gurugram"),
    ],
    "Himachal Pradesh": [
        ("Shimla", "Shimla"), ("Dharamshala", "Kangra"), ("Mandi", "Mandi"), ("Palampur", "Kangra"), ("Solan", "Solan"),
    ],
    "Jharkhand": [
        ("Ranchi", "Ranchi"), ("Dhanbad", "Dhanbad"), ("Deoghar", "Deoghar"), ("Giridih", "Giridih"),
        ("Hazaribagh", "Hazaribagh"), ("Adityapur", "Seraikela Kharsawan"), ("Medininagar", "Palamu"),
        ("Chas", "Bokaro"), ("Mango", "East Singhbhum"),
    ],
    "Karnataka": [
        ("Bengaluru", "Bengaluru Urban"), ("Mysuru", "Mysuru"), ("Hubballi Dharwad", "Dharwad"),
        ("Mangaluru", "Dakshina Kannada"), ("Belagavi", "Belagavi"), ("Kalaburagi", "Kalaburagi"), ("Ballari", "Ballari"),
        ("Vijayapura", "Vijayapura"), ("Shivamogga", "Shivamogga"), ("Davanagere", "Davanagere"), ("Tumakuru", "Tumakuru"),
    ],
    "Kerala": [
        ("Thiruvananthapuram", "Thiruvananthapuram"), ("Kochi", "Ernakulam"), ("Kozhikode", "Kozhikode"),
        ("Kollam", "Kollam"), ("Thrissur", "Thrissur"), ("Kannur", "Kannur"),
    ],
    "Madhya Pradesh": [
        ("Indore", "Indore"), ("Bhopal", "Bhopal"), ("Jabalpur", "Jabalpur"), ("Gwalior", "Gwalior"), ("Ujjain", "Ujjain"),
        ("Sagar", "Sagar"), ("Dewas", "Dewas"), ("Satna", "Satna"), ("Ratlam", "Ratlam"), ("Rewa", "Rewa"),
        ("Katni", "Katni"), ("Singrauli", "Singrauli"), ("Burhanpur", "Burhanpur"), ("Khandwa", "Khandwa"),
        ("Morena", "Morena"), ("Chhindwara", "Chhindwara"),
    ],
    "Maharashtra": [
        ("Mumbai", "Mumbai City"), ("Pune", "Pune"), ("Pimpri Chinchwad", "Pune"), ("Nagpur", "Nagpur"), ("Thane", "Thane"),
        ("Navi Mumbai", "Thane"), ("Kalyan Dombivli", "Thane"), ("Mira Bhayandar", "Thane"), ("Bhiwandi", "Thane"),
        ("Ulhasnagar", "Thane"), ("Vasai Virar", "Palghar"), ("Nashik", "Nashik"), ("Malegaon", "Nashik"),
        ("Chhatrapati Sambhajinagar", "Chhatrapati Sambhajinagar"), ("Solapur", "Solapur"), ("Kolhapur", "Kolhapur"),
        ("Ichalkaranji", "Kolhapur"), ("Sangli Miraj Kupwad", "Sangli"), ("Amravati", "Amravati"), ("Akola", "Akola"),
        ("Jalgaon", "Jalgaon"), ("Dhule", "Dhule"), ("Ahilyanagar", "Ahilyanagar"), ("Nanded", "Nanded"),
        ("Latur", "Latur"), ("Parbhani", "Parbhani"), ("Chandrapur", "Chandrapur"), ("Panvel", "Raigad"), ("Jalna", "Jalna"),
    ],
    "Manipur": [("Imphal", "Imphal West")],
    "Mizoram": [("Aizawl", "Aizawl")],
    "Odisha": [
        ("Bhubaneswar", "Khordha"), ("Cuttack", "Cuttack"), ("Berhampur", "Ganjam"), ("Sambalpur", "Sambalpur"),
        ("Rourkela", "Sundargarh"),
    ],
    "Punjab": [
        ("Ludhiana", "Ludhiana"), ("Amritsar", "Amritsar"), ("Jalandhar", "Jalandhar"), ("Patiala", "Patiala"),
        ("Bathinda", "Bathinda"), ("Mohali", "Sahibzada Ajit Singh Nagar"), ("Hoshiarpur", "Hoshiarpur"), ("Pathankot", "Pathankot"),
        ("Moga", "Moga"), ("Phagwara", "Kapurthala"), ("Abohar", "Fazilka"), ("Batala", "Gurdaspur"),
        ("Kapurthala", "Kapurthala"),
    ],
    "Rajasthan": [
        ("Jaipur", "Jaipur"), ("Jodhpur", "Jodhpur"), ("Kota", "Kota"), ("Bikaner", "Bikaner"), ("Ajmer", "Ajmer"),
        ("Udaipur", "Udaipur"), ("Bharatpur", "Bharatpur"),
    ],
    "Sikkim": [("Gangtok", "Gangtok")],
    "Tamil Nadu": [
        ("Chennai", "Chennai", CHENNAI_ZONES), ("Coimbatore", "Coimbatore"), ("Madurai", "Madurai"),
        ("Tiruchirappalli", "Tiruchirappalli"), ("Salem", "Salem"), ("Tirunelveli", "Tirunelveli"),
        ("Tiruppur", "Tiruppur"), ("Erode", "Erode"), ("Vellore", "Vellore"), ("Thoothukudi", "Thoothukudi"),
        ("Dindigul", "Dindigul"), ("Thanjavur", "Thanjavur"), ("Nagercoil", "Kanniyakumari"), ("Hosur", "Krishnagiri"),
        ("Avadi", "Tiruvallur"), ("Tambaram", "Chengalpattu"), ("Kumbakonam", "Thanjavur"), ("Karur", "Karur"),
        ("Cuddalore", "Cuddalore"), ("Kancheepuram", "Kancheepuram"), ("Sivakasi", "Virudhunagar"),
        ("Pudukkottai", "Pudukkottai"), ("Namakkal", "Namakkal"), ("Tiruvannamalai", "Tiruvannamalai"),
        ("Karaikudi", "Sivaganga"),
    ],
    "Telangana": [
        ("Hyderabad", "Hyderabad"), ("Warangal", "Hanumakonda"), ("Karimnagar", "Karimnagar"), ("Khammam", "Khammam"),
        ("Nizamabad", "Nizamabad"), ("Ramagundam", "Peddapalli"), ("Boduppal", "Medchal Malkajgiri"),
        ("Peerzadiguda", "Medchal Malkajgiri"), ("Jawaharnagar", "Medchal Malkajgiri"), ("Nizampet", "Medchal Malkajgiri"),
        ("Badangpet", "Ranga Reddy"), ("Bandlaguda Jagir", "Ranga Reddy"), ("Meerpet", "Ranga Reddy"),
    ],
    "Tripura": [("Agartala", "West Tripura")],
    "Uttar Pradesh": [
        ("Lucknow", "Lucknow"), ("Kanpur", "Kanpur Nagar"), ("Ghaziabad", "Ghaziabad"), ("Agra", "Agra"),
        ("Varanasi", "Varanasi"), ("Meerut", "Meerut"), ("Prayagraj", "Prayagraj"), ("Bareilly", "Bareilly"),
        ("Aligarh", "Aligarh"), ("Moradabad", "Moradabad"), ("Saharanpur", "Saharanpur"), ("Gorakhpur", "Gorakhpur"),
        ("Firozabad", "Firozabad"), ("Jhansi", "Jhansi"), ("Mathura Vrindavan", "Mathura"), ("Ayodhya", "Ayodhya"),
        ("Shahjahanpur", "Shahjahanpur"),
    ],
    "Uttarakhand": [
        ("Dehradun", "Dehradun"), ("Haridwar", "Haridwar"), ("Haldwani", "Nainital"), ("Roorkee", "Haridwar"),
        ("Kashipur", "Udham Singh Nagar"), ("Rudrapur", "Udham Singh Nagar"), ("Rishikesh", "Dehradun"),
        ("Kotdwar", "Pauri Garhwal"), ("Srinagar", "Pauri Garhwal"), ("Almora", "Almora"), ("Pithoragarh", "Pithoragarh"),
    ],
    "West Bengal": [
        ("Kolkata", "Kolkata"), ("Howrah", "Howrah"), ("Bidhannagar", "North 24 Parganas"),
        ("Asansol", "Paschim Bardhaman"), ("Durgapur", "Paschim Bardhaman"), ("Siliguri", "Darjeeling"),
        ("Chandannagar", "Hooghly"),
    ],
    "Delhi": [("Delhi", None)],  # one corporation for all Delhi districts; its zone names ("South", "West") are plain words
    "Chandigarh": [("Chandigarh", "Chandigarh")],
    "Jammu and Kashmir": [("Srinagar", "Srinagar"), ("Jammu", "Jammu")],
}
