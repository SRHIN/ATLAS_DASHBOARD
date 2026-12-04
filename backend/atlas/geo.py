"""State list, LGA counts and approximate centroids.
DEMO CODES: replace with official GRID3/OCHA P-codes and real boundaries
(data/boundaries/states.geojson, lgas.geojson, each feature with an `area_code` property)."""
STATES = [  # name, lga_count, lat, lon  (alphabetical, FCT after Enugu)
("Abia",17,5.45,7.52),("Adamawa",21,9.33,12.40),("Akwa Ibom",31,5.00,7.85),("Anambra",21,6.21,6.94),
("Bauchi",20,10.31,9.84),("Bayelsa",8,4.77,6.07),("Benue",23,7.34,8.74),("Borno",27,11.83,13.15),
("Cross River",18,5.87,8.60),("Delta",25,5.70,5.90),("Ebonyi",13,6.26,8.01),("Edo",18,6.63,5.93),
("Ekiti",16,7.72,5.31),("Enugu",17,6.54,7.44),("FCT",6,9.08,7.40),("Gombe",11,10.29,11.17),
("Imo",27,5.57,7.06),("Jigawa",27,12.23,9.56),("Kaduna",23,10.52,7.44),("Kano",44,11.99,8.52),
("Katsina",34,12.99,7.60),("Kebbi",21,11.50,4.20),("Kogi",21,7.73,6.69),("Kwara",16,8.97,4.39),
("Lagos",20,6.52,3.38),("Nasarawa",13,8.50,8.52),("Niger",25,9.93,5.60),("Ogun",20,7.00,3.35),
("Ondo",18,7.25,5.20),("Osun",30,7.56,4.52),("Oyo",33,8.12,3.42),("Plateau",17,9.22,9.52),
("Rivers",23,4.84,6.91),("Sokoto",23,13.06,5.24),("Taraba",16,7.87,10.78),("Yobe",17,12.29,11.75),
("Zamfara",14,12.17,6.23)]
assert len(STATES) == 37 and sum(s[1] for s in STATES) == 774
def state_code(i): return f"NG{i+1:03d}"
