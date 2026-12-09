"""Realistic dummy data generator for initial database population."""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta

from app.auth.security import hash_password
from app.database.connection import DatabaseManager
from app.database.init_db import initialize_database


def seed_database(db: DatabaseManager) -> bool:
    """Populate the database once with realistic pharmacy dummy data.

    Returns True if dummy data was inserted, False if already seeded.
    """
    initialize_database(db)

    with db.transaction() as conn:
        seeded_row = conn.execute(
            "SELECT setting_value FROM settings WHERE setting_key = 'seed_completed'"
        ).fetchone()
        user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if (seeded_row and seeded_row["setting_value"] == "1") or user_count > 0:
            return False

        today = date.today()
        now = datetime.now()
        rng = random.Random(42)

        # 1. Roles
        role_rows = conn.execute("SELECT role_id, role_name FROM roles").fetchall()
        role_map = {r["role_name"]: r["role_id"] for r in role_rows}

        # 2. Users
        users_data = [
            ("admin", hash_password("admin123"), "Dr. Alex Morgan", "admin@pharmacare.local", role_map["Admin"], 1),
            ("sales", hash_password("sales123"), "Jordan Taylor", "jordan.t@pharmacare.local", role_map["Sales"], 1),
            ("maya.rx", hash_password("sales123"), "Maya Patel", "maya.p@pharmacare.local", role_map["Sales"], 1),
            ("lucas.b", hash_password("admin123"), "Lucas Bennett", "lucas.b@pharmacare.local", role_map["Admin"], 0),
        ]
        conn.executemany(
            """
            INSERT INTO users (username, password_hash, full_name, email, role_id, is_active)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            users_data,
        )
        user_rows = conn.execute("SELECT user_id, username FROM users").fetchall()
        user_map = {r["username"]: r["user_id"] for r in user_rows}

        # 3. Categories (8 categories)
        categories_data = [
            ("Antibiotics", "Prescription antimicrobials and antibacterial agents."),
            ("Painkillers", "Analgesics, NSAIDs, and antipyretic medications."),
            ("Vitamins", "Daily multivitamins, minerals, and nutritional supplements."),
            ("Skincare", "Topical dermatological creams, ointments, and cleansers."),
            ("Cold & Flu", "Decongestants, antihistamines, cough syrups, and lozenges."),
            ("First Aid", "Antiseptics, wound dressings, bandages, and emergency care."),
            ("Cardiovascular", "Blood pressure, cholesterol, and heart health therapies."),
            ("Medical Supplies", "Diagnostic devices, syringes, thermometers, and PPE."),
        ]
        conn.executemany(
            "INSERT INTO categories (category_name, description) VALUES (?, ?)",
            categories_data,
        )
        cat_rows = conn.execute("SELECT category_id, category_name FROM categories").fetchall()
        cat_map = {r["category_name"]: r["category_id"] for r in cat_rows}

        # 4. Suppliers (10 suppliers)
        suppliers_data = [
            ("Elena Vance", "+1-555-301-1101", "orders@medlineglobal.com", "100 Supply Blvd, Chicago, IL", "MedLine Global Pharma", "Primary distributor for antibiotics and OTC."),
            ("Marcus Reed", "+1-555-302-2202", "m.reed@apexbiosupply.com", "45 Innovation Way, Boston, MA", "Apex BioSupply Corp", "Cold-chain and cardiovascular stock."),
            ("Priya Nair", "+1-555-303-3303", "supply@vitahealthdist.com", "789 Wellness Dr, Austin, TX", "VitaHealth Distributors", "Vitamins, minerals, and wellness lines."),
            ("David Kim", "+1-555-304-4404", "dkim@pacificmeds.com", "210 Harbor Rd, Seattle, WA", "Pacific Coast Pharmaceuticals", "Dermatology and topical skincare."),
            ("Hannah Brooks", "+1-555-305-5505", "sales@sterilecare.com", "88 Logistics Pkwy, Newark, NJ", "SterileCare Medical Co.", "First aid and sterile medical supplies."),
            ("Carlos Mendez", "+1-555-306-6606", "cmendez@summitpharma.com", "501 Commerce St, Dallas, TX", "Summit Pharma Wholesale", "Fast 24h replenishment partner."),
            ("Sophia Chen", "+1-555-307-7707", "orders@nordichealth.com", "12 Parkway Ave, Minneapolis, MN", "Nordic Health Labs", "Generic analgesics and cold remedies."),
            ("Omar Farooq", "+1-555-308-8808", "omar@atlasgenerics.com", "340 Industrial Way, Atlanta, GA", "Atlas Generics Ltd.", "High-volume generic prescriptions."),
            ("Claire Bennett", "+1-555-309-9909", "cbennett@premiercare.com", "670 Meridian St, Denver, CO", "PremierCare Logistics", "Diagnostics and medical devices."),
            ("Liam O'Connor", "+1-555-310-1010", "liam@emeraldmedical.com", "92 Oakwood Ln, Philadelphia, PA", "Emerald Medical Supply", "Bandages, PPE, and clinic consumables."),
        ]
        conn.executemany(
            """
            INSERT INTO suppliers (supplier_name, phone_number, email, address, company_name, notes)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            suppliers_data,
        )
        supplier_ids = [r["supplier_id"] for r in conn.execute("SELECT supplier_id FROM suppliers ORDER BY supplier_id").fetchall()]

        # 5. Customers (20 customers)
        customers_data = [
            ("Alice Johnson", "+1-555-701-0001", "14 Maple St, Apt 2B", "Regular vitamin customer."),
            ("Robert Williams", "+1-555-701-0002", "89 Pine Ave", "Monthly blood pressure refills."),
            ("Emily Davis", "+1-555-701-0003", "203 Cedar Ln", "Prefers generic alternatives."),
            ("Michael Brown", "+1-555-701-0004", "56 Birch Rd", "Allergic to sulfa drugs."),
            ("Sarah Miller", "+1-555-701-0005", "712 Elm Blvd", "Pediatric family customer."),
            ("James Wilson", "+1-555-701-0006", "34 Spruce Ct", "Needs large-print labels."),
            ("Olivia Martinez", "+1-555-701-0007", "905 Oak Dr", "Skincare consultation client."),
            ("William Anderson", "+1-555-701-0008", "118 Walnut St", "Senior citizen discount eligible."),
            ("Sophia Thomas", "+1-555-701-0009", "421 Chestnut Way", "Seasonal allergy buyer."),
            ("Benjamin Taylor", "+1-555-701-0010", "63 Sycamore Pl", "Walk-in clinic patient."),
            ("Isabella Moore", "+1-555-701-0011", "275 Willow Creek", "Frequent first-aid supplies."),
            ("Daniel Jackson", "+1-555-701-0012", "810 Highland Rd", "Diabetic care monitor user."),
            ("Mia White", "+1-555-701-0013", "19 Riverview Ter", "Prefers afternoon pickup."),
            ("Ethan Harris", "+1-555-701-0014", "540 Sunset Blvd", "Athletic injury supplies."),
            ("Charlotte Martin", "+1-555-701-0015", "308 Meadowbrook Dr", "No special notes."),
            ("Alexander Thompson", "+1-555-701-0016", "77 Forest Hill Rd", "Chronic pain management."),
            ("Amelia Garcia", "+1-555-701-0017", "462 Parkside Ave", "Frequent OTC buyer."),
            ("Henry Robinson", "+1-555-701-0018", "129 Harbor View", "Prefers brand-name analgesics."),
            ("Evelyn Clark", "+1-555-701-0019", "615 Garden St", "Skincare & vitamins."),
            ("Sebastian Lewis", "+1-555-701-0020", "884 University Ave", "Student clinic referral."),
        ]
        conn.executemany(
            "INSERT INTO customers (full_name, phone_number, address, notes) VALUES (?, ?, ?, ?)",
            customers_data,
        )
        customer_ids = [r["customer_id"] for r in conn.execute("SELECT customer_id FROM customers ORDER BY customer_id").fetchall()]

        # 6. Medicines (44 medicines across all 8 categories)
        # Format: (name, barcode, category, ingredient, manufacturer, desc, selling_price, min_stock, location, status)
        medicines_spec = [
            # Antibiotics (6)
            ("Amoxicillin 500mg Capsules", "890100100001", "Antibiotics", "Amoxicillin Trihydrate", "Sandoz", "Broad-spectrum penicillin antibiotic, 21 capsules.", 14.50, 20, "Shelf A-01", "Active"),
            ("Azithromycin 250mg Tablets", "890100100002", "Antibiotics", "Azithromycin Dihydrate", "Pfizer", "Macrolide antibiotic Z-Pak, 6 tablets.", 18.75, 15, "Shelf A-02", "Active"),
            ("Ciprofloxacin 500mg Tablets", "890100100003", "Antibiotics", "Ciprofloxacin HCl", "Bayer", "Fluoroquinolone antibiotic, 14 tablets.", 22.00, 15, "Shelf A-03", "Active"),
            ("Doxycycline 100mg Capsules", "890100100004", "Antibiotics", "Doxycycline Hyclate", "Teva", "Tetracycline antibiotic, 20 capsules.", 16.40, 15, "Shelf A-04", "Active"),
            ("Cephalexin 500mg Capsules", "890100100005", "Antibiotics", "Cephalexin Monohydrate", "Lupin", "First-generation cephalosporin, 28 capsules.", 15.25, 18, "Shelf A-05", "Active"),
            ("Metronidazole 400mg Tablets", "890100100006", "Antibiotics", "Metronidazole", "Sanofi", "Antibacterial & antiprotozoal, 21 tablets.", 12.80, 15, "Shelf A-06", "Active"),

            # Painkillers (6)
            ("Paracetamol 500mg Tablets", "890100200001", "Painkillers", "Acetaminophen", "GSK", "Fever reducer and mild pain reliever, 24 tablets.", 5.99, 30, "Shelf B-01", "Active"),
            ("Ibuprofen 400mg Coated", "890100200002", "Painkillers", "Ibuprofen", "Abbott", "Anti-inflammatory NSAID tablets, 30 count.", 8.50, 25, "Shelf B-02", "Active"),
            ("Naproxen Sodium 220mg", "890100200003", "Painkillers", "Naproxen Sodium", "Bayer", "12-hour relief for muscle and joint pain, 24 tabs.", 10.25, 20, "Shelf B-03", "Active"),
            ("Diclofenac Gel 1% 50g", "890100200004", "Painkillers", "Diclofenac Diethylamine", "Novartis", "Topical NSAID arthritis pain gel.", 14.90, 12, "Shelf B-04", "Active"),
            ("Aspirin 325mg Enteric", "890100200005", "Painkillers", "Acetylsalicylic Acid", "Bayer", "Enteric coated analgesic tablets, 50 count.", 7.20, 20, "Shelf B-05", "Active"),
            ("Ketoprofen 50mg Capsules", "890100200006", "Painkillers", "Ketoprofen", "Sanofi", "Targeted anti-inflammatory capsules, 20 count.", 13.40, 10, "Shelf B-06", "Active"),

            # Vitamins (6)
            ("Vitamin D3 2000 IU Softgels", "890100300001", "Vitamins", "Cholecalciferol", "NatureMade", "Bone and immune support, 90 softgels.", 13.99, 20, "Shelf C-01", "Active"),
            ("Vitamin C 1000mg Chewable", "890100300002", "Vitamins", "Ascorbic Acid", "Centrum", "Antioxidant immune formula, 60 tablets.", 11.50, 20, "Shelf C-02", "Active"),
            ("B-Complex + Zinc Tablets", "890100300003", "Vitamins", "B Vitamins & Zinc", "Solgar", "Energy metabolism support, 60 tablets.", 16.80, 15, "Shelf C-03", "Active"),
            ("Omega-3 Fish Oil 1000mg", "890100300004", "Vitamins", "EPA / DHA Omega-3", "Nordic Naturals", "Cardiovascular and joint supplement, 60 softgels.", 24.50, 15, "Shelf C-04", "Active"),
            ("Calcium + Magnesium + D3", "890100300005", "Vitamins", "Calcium Carbonate", "NatureMade", "Bone density formula, 90 tablets.", 15.60, 15, "Shelf C-05", "Active"),
            ("Iron Bisglycinate 25mg", "890100300006", "Vitamins", "Ferrous Bisglycinate", "Thorne", "Gentle non-constipating iron supplement, 60 caps.", 17.25, 12, "Shelf C-06", "Active"),

            # Skincare (5)
            ("Hydrocortisone 1% Cream 30g", "890100400001", "Skincare", "Hydrocortisone", "Johnson & Johnson", "Anti-itch relief for eczema and rashes.", 9.40, 15, "Shelf D-01", "Active"),
            ("Clotrimazole 1% Antifungal", "890100400002", "Skincare", "Clotrimazole", "Bayer", "Topical antifungal cream 30g.", 11.20, 15, "Shelf D-02", "Active"),
            ("Benzoyl Peroxide 5% Gel", "890100400003", "Skincare", "Benzoyl Peroxide", "Galderma", "Acne treatment wash and gel 45g.", 15.90, 12, "Shelf D-03", "Active"),
            ("Ceramide Barrier Lotion 200ml", "890100400004", "Skincare", "Ceramides & Hyaluronic Acid", "CeraVe", "Fragrance-free daily moisturizing lotion.", 18.50, 15, "Shelf D-04", "Active"),
            ("Mupirocin 2% Ointment 15g", "890100400005", "Skincare", "Mupirocin", "GSK", "Topical antibiotic ointment for skin infections.", 19.75, 10, "Shelf D-05", "Active"),

            # Cold & Flu (6)
            ("Cetirizine 10mg Allergy Tabs", "890100500001", "Cold & Flu", "Cetirizine HCl", "UCB Pharma", "24-hour non-drowsy allergy relief, 30 tablets.", 12.99, 25, "Shelf E-01", "Active"),
            ("Loratadine 10mg Tablets", "890100500002", "Cold & Flu", "Loratadine", "Bayer", "Once-daily antihistamine, 30 tablets.", 13.50, 20, "Shelf E-02", "Active"),
            ("Dextromethorphan Syrup 120ml", "890100500003", "Cold & Flu", "Dextromethorphan HBr", "Reckitt", "Dry cough suppressant oral liquid.", 9.80, 18, "Shelf E-03", "Active"),
            ("Guaifenesin Expectorant 200ml", "890100500004", "Cold & Flu", "Guaifenesin", "Reckitt", "Chest congestion & mucus relief syrup.", 11.40, 15, "Shelf E-04", "Active"),
            ("Oxymetazoline Nasal Spray 15ml", "890100500005", "Cold & Flu", "Oxymetazoline HCl", "Merck", "Fast-acting nasal decongestant spray.", 8.95, 15, "Shelf E-05", "Active"),
            ("Menthol Throat Lozenges 24pk", "890100500006", "Cold & Flu", "Menthol & Eucalyptus", "Ricola", "Soothing sore throat lozenges.", 5.40, 25, "Shelf E-06", "Active"),

            # First Aid (5)
            ("Povidone-Iodine Solution 120ml", "890100600001", "First Aid", "Povidone-Iodine 10%", "Betadine", "Topical antiseptic solution for wounds.", 8.25, 15, "Shelf F-01", "Active"),
            ("Chlorhexidine Wound Spray 100ml", "890100600002", "First Aid", "Chlorhexidine Gluconate", "MedLine", "Sting-free antiseptic wound cleanser.", 9.60, 15, "Shelf F-02", "Active"),
            ("Sterile Gauze Pads 4x4 (50pk)", "890100600003", "First Aid", "100% Cotton Gauze", "3M Health", "Individually wrapped sterile dressings.", 10.90, 20, "Shelf F-03", "Active"),
            ("Elastic Compression Bandage", "890100600004", "First Aid", "Latex-Free Elastic", "ACE Medical", "3-inch supportive wrap with clips.", 6.75, 15, "Shelf F-04", "Active"),
            ("Burn Relief Hydrogel 60g", "890100600005", "First Aid", "Lidocaine & Aloe", "Water-Jel", "Cooling sterile gel for minor burns.", 11.80, 12, "Shelf F-05", "Active"),

            # Cardiovascular (5)
            ("Atorvastatin 20mg Tablets", "890100700001", "Cardiovascular", "Atorvastatin Calcium", "Pfizer", "Cholesterol-lowering statin, 30 tablets.", 21.50, 20, "Shelf G-01", "Active"),
            ("Lisinopril 10mg Tablets", "890100700002", "Cardiovascular", "Lisinopril", "AstraZeneca", "ACE inhibitor for hypertension, 30 tablets.", 14.20, 20, "Shelf G-02", "Active"),
            ("Amlodipine 5mg Tablets", "890100700003", "Cardiovascular", "Amlodipine Besylate", "Novartis", "Calcium channel blocker, 30 tablets.", 15.10, 18, "Shelf G-03", "Active"),
            ("Metformin 500mg ER Tablets", "890100700004", "Cardiovascular", "Metformin HCl", "Merck", "Extended-release blood glucose control, 60 tabs.", 12.90, 25, "Shelf G-04", "Active"),
            ("Losartan Potassium 50mg", "890100700005", "Cardiovascular", "Losartan Potassium", "Merck", "ARB blood pressure medication, 30 tablets.", 16.40, 18, "Shelf G-05", "Active"),

            # Medical Supplies (5)
            ("Digital Oral Thermometer", "890100800001", "Medical Supplies", "N/A (Device)", "Omron", "Fast 10-second fever thermometer with memory.", 14.99, 10, "Shelf H-01", "Active"),
            ("Nitrile Exam Gloves (100pk)", "890100800002", "Medical Supplies", "Nitrile Polymer", "Kimberly-Clark", "Powder-free medical exam gloves, Medium.", 16.50, 20, "Shelf H-02", "Active"),
            ("Blood Glucose Test Strips (50)", "890100800003", "Medical Supplies", "Glucose Dehydrogenase", "Roche", "Accu-Chek compatible diagnostic strips.", 29.90, 15, "Shelf H-03", "Active"),
            ("Fingertip Pulse Oximeter", "890100800004", "Medical Supplies", "N/A (Device)", "Beurer", "SpO2 and pulse rate OLED monitor.", 34.50, 8, "Shelf H-04", "Active"),
            ("Insulin Pen Needles 32G (100)", "890100800005", "Medical Supplies", "Sterile Stainless Steel", "BD Medical", "Ultra-fine 4mm pen needles.", 22.75, 12, "Shelf H-05", "Active"),
        ]

        conn.executemany(
            """
            INSERT INTO medicines (
                medicine_name, barcode, category_id, active_ingredient,
                manufacturer, description, selling_price, min_stock_level,
                current_stock_qty, storage_location, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
            """,
            [
                (
                    name, barcode, cat_map[cat], ingr, mfg, desc, price, min_lvl, loc, status
                )
                for (name, barcode, cat, ingr, mfg, desc, price, min_lvl, loc, status) in medicines_spec
            ],
        )

        med_rows = conn.execute(
            "SELECT medicine_id, medicine_name, selling_price, min_stock_level FROM medicines ORDER BY medicine_id"
        ).fetchall()

        # 7. Batches (~58 batches with rich edge cases: sufficient, low stock, out of stock, expiring soon, expired)
        # We pick specific indices for edge cases so every scenario is guaranteed present!
        # Indices (0-based out of 44):
        # Out of stock: 5 (Metronidazole), 22 (Mupirocin), 37 (Metformin - 0 active stock + 1 expired batch!)
        # Low stock: 2 (Ciprofloxacin: qty 7 <= 15), 11 (Ketoprofen: qty 4 <= 10), 17 (Iron: qty 5 <= 12), 27 (Oxymetazoline: qty 6 <= 15), 39 (Thermometer: qty 3 <= 10)
        # Approaching expiration (within 30 days): 1 (Azithromycin: +8d), 8 (Naproxen: +14d), 14 (B-Complex: +21d), 24 (Loratadine: +11d), 35 (Lisinopril: +19d)
        # Expired batches (< today): 4 (Cephalexin has 1 expired + 1 active), 19 (Clotrimazole has 1 expired + 1 active), 37 (Metformin has ONLY 1 expired batch -> 0 available!), 41 (Glucose strips has 1 expired + 1 active)
        out_of_stock_idxs = {5, 22, 37}
        low_stock_map = {2: 7, 11: 4, 17: 5, 27: 6, 39: 3}
        expiring_soon_days = {1: 8, 8: 14, 14: 21, 24: 11, 35: 19}
        expired_map = {4: -12, 19: -28, 37: -15, 41: -45}

        batch_records = []
        for idx, med in enumerate(med_rows):
            med_id = med["medicine_id"]
            sell_price = float(med["selling_price"])
            buy_price = round(sell_price * 0.62, 2)
            sup_id = supplier_ids[idx % len(supplier_ids)]

            # Add expired batch if designated
            if idx in expired_map:
                exp_d = today + timedelta(days=expired_map[idx])
                mfg_d = exp_d - timedelta(days=540)
                qty = 14 if idx == 37 else 9
                batch_records.append(
                    (
                        med_id,
                        f"BCH-{med_id:03d}-EXP",
                        buy_price,
                        sell_price,
                        qty,
                        mfg_d.isoformat(),
                        exp_d.isoformat(),
                        sup_id,
                        "Expired",
                    )
                )

            if idx in out_of_stock_idxs:
                # If index 5 or 22, create a depleted batch (qty 0) so batch history exists
                if idx != 37:
                    mfg_d = today - timedelta(days=180)
                    exp_d = today + timedelta(days=360)
                    batch_records.append(
                        (
                            med_id,
                            f"BCH-{med_id:03d}-01",
                            buy_price,
                            sell_price,
                            0,
                            mfg_d.isoformat(),
                            exp_d.isoformat(),
                            sup_id,
                            "Depleted",
                        )
                    )
                continue

            if idx in low_stock_map:
                mfg_d = today - timedelta(days=120)
                exp_d = today + timedelta(days=240)
                batch_records.append(
                    (
                        med_id,
                        f"BCH-{med_id:03d}-01",
                        buy_price,
                        sell_price,
                        low_stock_map[idx],
                        mfg_d.isoformat(),
                        exp_d.isoformat(),
                        sup_id,
                        "Active",
                    )
                )
                continue

            if idx in expiring_soon_days:
                # Expiring soon primary batch + secondary fresher batch for some
                exp_d = today + timedelta(days=expiring_soon_days[idx])
                mfg_d = exp_d - timedelta(days=365)
                batch_records.append(
                    (
                        med_id,
                        f"BCH-{med_id:03d}-01",
                        buy_price,
                        sell_price,
                        22,
                        mfg_d.isoformat(),
                        exp_d.isoformat(),
                        sup_id,
                        "Active",
                    )
                )
                if idx in (1, 14):
                    batch_records.append(
                        (
                            med_id,
                            f"BCH-{med_id:03d}-02",
                            round(buy_price * 1.03, 2),
                            sell_price,
                            35,
                            (today - timedelta(days=45)).isoformat(),
                            (today + timedelta(days=420)).isoformat(),
                            supplier_ids[(idx + 2) % len(supplier_ids)],
                            "Active",
                        )
                    )
                continue

            # Standard sufficient-stock medicine: 1 or 2 healthy batches
            mfg_1 = today - timedelta(days=rng.randint(60, 180))
            exp_1 = today + timedelta(days=rng.randint(150, 480))
            qty_1 = rng.randint(35, 95)
            batch_records.append(
                (
                    med_id,
                    f"BCH-{med_id:03d}-01",
                    buy_price,
                    sell_price,
                    qty_1,
                    mfg_1.isoformat(),
                    exp_1.isoformat(),
                    sup_id,
                    "Active",
                )
            )
            if idx % 3 == 0:
                mfg_2 = today - timedelta(days=rng.randint(20, 60))
                exp_2 = today + timedelta(days=rng.randint(500, 720))
                qty_2 = rng.randint(25, 60)
                batch_records.append(
                    (
                        med_id,
                        f"BCH-{med_id:03d}-02",
                        round(buy_price * 0.98, 2),
                        sell_price,
                        qty_2,
                        mfg_2.isoformat(),
                        exp_2.isoformat(),
                        supplier_ids[(idx + 1) % len(supplier_ids)],
                        "Active",
                    )
                )

        conn.executemany(
            """
            INSERT INTO batches (
                medicine_id, batch_number, purchase_price, selling_price,
                quantity, manufacturing_date, expiry_date, supplier_id, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            batch_records,
        )

        # Sync initial available current_stock_qty on medicines
        conn.execute(
            """
            UPDATE medicines
            SET current_stock_qty = COALESCE((
                SELECT SUM(b.quantity)
                FROM batches b
                WHERE b.medicine_id = medicines.medicine_id
                  AND b.status = 'Active'
                  AND date(b.expiry_date) >= date(?)
            ), 0)
            """,
            (today.isoformat(),),
        )

        # Fetch all active batches for building realistic purchases, sales, and movements
        active_batches = conn.execute(
            """
            SELECT b.batch_id, b.medicine_id, b.batch_number, b.purchase_price,
                   b.selling_price, b.quantity, b.manufacturing_date, b.expiry_date,
                   b.supplier_id, m.current_stock_qty
            FROM batches b
            JOIN medicines m ON m.medicine_id = b.medicine_id
            WHERE b.status = 'Active' AND b.quantity > 10
            ORDER BY b.medicine_id, date(b.expiry_date) ASC
            """
        ).fetchall()

        # 8. Purchases (15 purchases: 13 Received + 2 Pending)
        for p_idx in range(15):
            sup_id = supplier_ids[p_idx % len(supplier_ids)]
            is_received = p_idx < 13
            p_status = "Received" if is_received else "Pending"
            p_dt = (now - timedelta(days=max(1, 32 - p_idx * 2))).strftime("%Y-%m-%d %H:%M:%S")
            rec_dt = (now - timedelta(days=max(0, 31 - p_idx * 2))).strftime("%Y-%m-%d %H:%M:%S") if is_received else None

            # Pick 2 items per purchase
            item_a = active_batches[(p_idx * 2) % len(active_batches)]
            item_b = active_batches[(p_idx * 2 + 1) % len(active_batches)]
            items_for_p = [item_a] if item_a["medicine_id"] == item_b["medicine_id"] else [item_a, item_b]

            total_cost = 0.0
            p_items_rows = []
            for it in items_for_p:
                qty = rng.randint(15, 35)
                unit_cost = float(it["purchase_price"])
                total_cost += qty * unit_cost
                batch_no = it["batch_number"] if is_received else f"BCH-NEW-{p_idx+1:02d}-{it['medicine_id']}"
                mfg_d = it["manufacturing_date"] if is_received else (today - timedelta(days=15)).isoformat()
                exp_d = it["expiry_date"] if is_received else (today + timedelta(days=450)).isoformat()
                p_items_rows.append(
                    (it["medicine_id"], batch_no, qty, unit_cost, float(it["selling_price"]), mfg_d, exp_d)
                )

            cur = conn.execute(
                """
                INSERT INTO purchases (supplier_id, user_id, total_cost, status, purchase_date, received_date, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sup_id,
                    user_map["admin"],
                    round(total_cost, 2),
                    p_status,
                    p_dt,
                    rec_dt,
                    f"Scheduled restock order #{p_idx + 1}" if is_received else "Awaiting carrier delivery",
                ),
            )
            purchase_id = cur.lastrowid

            for (m_id, b_no, qty, p_price, s_price, m_d, e_d) in p_items_rows:
                conn.execute(
                    """
                    INSERT INTO purchase_items (
                        purchase_id, medicine_id, batch_number, quantity,
                        purchase_price, selling_price, manufacturing_date, expiry_date
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (purchase_id, m_id, b_no, qty, p_price, s_price, m_d, e_d),
                )

            # Log historical stock movements for received purchases (already reflected in initial batch qty)
            if is_received:
                for idx_it, it in enumerate(items_for_p):
                    qty = p_items_rows[idx_it][2]
                    curr_q = int(it["current_stock_qty"])
                    prev_q = max(0, curr_q - qty)
                    conn.execute(
                        """
                        INSERT INTO stock_movements (
                            medicine_id, batch_id, movement_type, previous_quantity,
                            quantity_changed, new_quantity, movement_date, user_id, notes
                        ) VALUES (?, ?, 'Purchase', ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            it["medicine_id"],
                            it["batch_id"],
                            prev_q,
                            qty,
                            prev_q + qty,
                            rec_dt,
                            user_map["admin"],
                            f"Received Purchase #{purchase_id}",
                        ),
                    )

        # 9. Historical Sales (34 sales across last 28 days + today)
        sales_users = [user_map["sales"], user_map["maya.rx"], user_map["admin"]]
        for s_idx in range(34):
            # Put 5 sales today, remaining spread across last 27 days
            if s_idx < 5:
                s_dt = (now - timedelta(hours=s_idx + 1)).strftime("%Y-%m-%d %H:%M:%S")
            else:
                days_ago = ((s_idx - 5) % 27) + 1
                s_dt = (now - timedelta(days=days_ago, hours=rng.randint(1, 8))).strftime("%Y-%m-%d %H:%M:%S")

            cashier_id = sales_users[s_idx % len(sales_users)]
            cust_id = customer_ids[s_idx % len(customer_ids)] if s_idx % 4 != 0 else None

            num_items = 2 if s_idx % 3 == 0 else 1
            chosen_batches = []
            for k in range(num_items):
                b = active_batches[(s_idx * 3 + k * 5) % len(active_batches)]
                if b["batch_id"] not in {x["batch_id"] for x in chosen_batches}:
                    chosen_batches.append(b)

            sale_total = 0.0
            sale_items_spec = []
            for b in chosen_batches:
                qty_sold = rng.randint(1, 4)
                unit_p = float(b["selling_price"])
                line_total = round(qty_sold * unit_p, 2)
                sale_total += line_total
                sale_items_spec.append((b["medicine_id"], b["batch_id"], qty_sold, unit_p, line_total, int(b["current_stock_qty"])))

            cur = conn.execute(
                """
                INSERT INTO sales (customer_id, sales_user_id, total_amount, status, notes, sale_date)
                VALUES (?, ?, ?, 'Completed', ?, ?)
                """,
                (cust_id, cashier_id, round(sale_total, 2), "Counter dispense", s_dt),
            )
            sale_id = cur.lastrowid

            for (m_id, b_id, qty_sold, unit_p, line_total, curr_q) in sale_items_spec:
                conn.execute(
                    """
                    INSERT INTO sale_items (sale_id, medicine_id, batch_id, quantity_sold, selling_price, total_value)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (sale_id, m_id, b_id, qty_sold, unit_p, line_total),
                )
                conn.execute(
                    """
                    INSERT INTO stock_movements (
                        medicine_id, batch_id, movement_type, previous_quantity,
                        quantity_changed, new_quantity, movement_date, user_id, notes
                    ) VALUES (?, ?, 'Sale', ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        m_id,
                        b_id,
                        curr_q + qty_sold,
                        -qty_sold,
                        curr_q,
                        s_dt,
                        cashier_id,
                        f"Sale #{sale_id}",
                    ),
                )

        # Add a couple of Adjustment movements so all 4 movement types are represented
        for adj_idx in range(3):
            b = active_batches[adj_idx]
            curr_q = int(b["current_stock_qty"])
            conn.execute(
                """
                INSERT INTO stock_movements (
                    medicine_id, batch_id, movement_type, previous_quantity,
                    quantity_changed, new_quantity, movement_date, user_id, notes
                ) VALUES (?, ?, 'Adjustment', ?, ?, ?, ?, ?, ?)
                """,
                (
                    b["medicine_id"],
                    b["batch_id"],
                    curr_q + 2,
                    -2,
                    curr_q,
                    (now - timedelta(days=adj_idx + 2)).strftime("%Y-%m-%d %H:%M:%S"),
                    user_map["admin"],
                    "Cycle count audit reconciliation",
                ),
            )

        # 10. Notifications (for low stock, out of stock, expiring soon, expired, and purchase received)
        med_lookup = {r["medicine_id"]: r["medicine_name"] for r in med_rows}
        notif_rows = []

        low_meds = conn.execute(
            "SELECT medicine_id, medicine_name, current_stock_qty, min_stock_level FROM medicines WHERE current_stock_qty > 0 AND current_stock_qty <= min_stock_level"
        ).fetchall()
        for m in low_meds:
            notif_rows.append(
                (
                    f"Low stock alert: {m['medicine_name']} has {m['current_stock_qty']} units remaining (min {m['min_stock_level']}).",
                    "low_stock",
                    "medicine",
                    m["medicine_id"],
                    0,
                )
            )

        oos_meds = conn.execute(
            "SELECT medicine_id, medicine_name FROM medicines WHERE current_stock_qty = 0"
        ).fetchall()
        for m in oos_meds:
            notif_rows.append(
                (
                    f"Out of stock: {m['medicine_name']} has 0 available units.",
                    "out_of_stock",
                    "medicine",
                    m["medicine_id"],
                    0,
                )
            )

        exp_soon = conn.execute(
            """
            SELECT b.batch_id, b.batch_number, b.expiry_date, m.medicine_name
            FROM batches b
            JOIN medicines m ON m.medicine_id = b.medicine_id
            WHERE b.status = 'Active'
              AND b.quantity > 0
              AND date(b.expiry_date) >= date(?)
              AND date(b.expiry_date) <= date(?)
            """,
            (today.isoformat(), (today + timedelta(days=30)).isoformat()),
        ).fetchall()
        for b in exp_soon:
            notif_rows.append(
                (
                    f"Expiring soon: {b['medicine_name']} (Batch {b['batch_number']}) expires on {b['expiry_date']}.",
                    "expiring_soon",
                    "batch",
                    b["batch_id"],
                    0,
                )
            )

        expired_b = conn.execute(
            """
            SELECT b.batch_id, b.batch_number, b.expiry_date, b.quantity, m.medicine_name
            FROM batches b
            JOIN medicines m ON m.medicine_id = b.medicine_id
            WHERE b.status = 'Expired'
            """
        ).fetchall()
        for b in expired_b:
            notif_rows.append(
                (
                    f"Expired batch: {b['medicine_name']} (Batch {b['batch_number']}, {b['quantity']} units) expired on {b['expiry_date']} and is blocked from sale.",
                    "expired",
                    "batch",
                    b["batch_id"],
                    0,
                )
            )

        notif_rows.append(
            ("Purchase #13 from VitaHealth Distributors was received and added to inventory.", "purchase_received", "purchase", 13, 1)
        )

        conn.executemany(
            """
            INSERT INTO notifications (message, type, related_entity, related_id, is_read)
            VALUES (?, ?, ?, ?, ?)
            """,
            notif_rows,
        )

        # 11. Activity Logs
        activity_examples = [
            (user_map["admin"], "admin", "System Seed", "Initialized PharmaCare Pro database with catalog and baseline inventory.", (now - timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")),
            (user_map["admin"], "admin", "Receive Purchase", "Marked Purchase #13 as Received and updated batch inventory.", (now - timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S")),
            (user_map["admin"], "admin", "Stock Adjustment", "Performed cycle count audit reconciliation on shelf A-01.", (now - timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S")),
            (user_map["sales"], "sales", "User Login", "Sales user 'sales' logged into POS terminal.", (now - timedelta(hours=5)).strftime("%Y-%m-%d %H:%M:%S")),
            (user_map["sales"], "sales", "Record Sale", "Completed counter sale #30.", (now - timedelta(hours=4)).strftime("%Y-%m-%d %H:%M:%S")),
            (user_map["maya.rx"], "maya.rx", "Record Sale", "Completed counter sale #32.", (now - timedelta(hours=2)).strftime("%Y-%m-%d %H:%M:%S")),
        ]
        conn.executemany(
            """
            INSERT INTO activity_logs (user_id, username, action, description, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            activity_examples,
        )

        # Mark seed as completed
        conn.execute(
            "INSERT OR REPLACE INTO settings (setting_key, setting_value) VALUES ('seed_completed', '1')"
        )
        return True


if __name__ == "__main__":
    manager = DatabaseManager()
    inserted = seed_database(manager)
    print("Dummy data seeded." if inserted else "Database already seeded; skipped.")
