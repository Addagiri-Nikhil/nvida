import os
import re
import pandas as pd
import numpy as np
from flask import Flask, request, jsonify, render_template, send_from_directory
from flask_cors import CORS
try:
    from transformers import AutoTokenizer, AutoModelForSeq2SeqLM
    import torch
    TRANSFORMERS_AVAILABLE = True
except ImportError:
    TRANSFORMERS_AVAILABLE = False

app = Flask(__name__, static_folder='static', template_folder='templates')
CORS(app)

# Global database dictionary to store preprocessed student records for sub-millisecond lookup
STUDENT_DB = {}
# Transformer model variables
tokenizer = None
model = None

# Initialize FLAN-T5 LLM Model
def init_llm():
    global tokenizer, model
    if not TRANSFORMERS_AVAILABLE:
        print("Machine learning libraries (torch/transformers) not installed. Using rule-based fallback mode.")
        return
    print("Initializing FLAN-T5 LLM Model...")
    try:
        model_name = "google/flan-t5-small"
        tokenizer = AutoTokenizer.from_pretrained(model_name)
        model = AutoModelForSeq2SeqLM.from_pretrained(model_name)
        print("LLM Model loaded successfully!")
    except Exception as e:
        print(f"Error loading LLM Model: {e}")

# Load and merge Excel database sheets
def load_student_data():
    global STUDENT_DB
    print("Parsing Excel database...")
    
    base_dir = os.path.dirname(os.path.abspath(__file__))
    attendance_file = os.path.join(base_dir, "attendance.xlsx")
    timetable_file = os.path.join(base_dir, "timetable.xlsx")
    
    # Debug directory listings for Vercel packaging verification
    try:
        print(f"Vercel Base Directory: {base_dir}")
        print(f"CWD: {os.getcwd()}")
        if os.path.exists(base_dir):
            print(f"Files in base_dir: {os.listdir(base_dir)}")
        else:
            print("base_dir does not exist!")
    except Exception as path_err:
        print(f"Error listing path: {path_err}")

    if not os.path.exists(attendance_file) or not os.path.exists(timetable_file):
        print(f"Warning: excel sheets missing in the directory: {base_dir}")
        return

    try:
        # 1. Parse Attendance (Sheet: 11.06.2026)
        att_df = pd.read_excel(attendance_file, sheet_name="11.06.2026", header=None)
        # Row 2 contains columns. Row 3 onwards contains data
        att_headers = att_df.iloc[2].tolist()
        att_data = att_df.iloc[3:].copy()
        att_data.columns = att_headers
        
        # 2. Parse Timetable Section Details (Sheet: Fullstck & CC (SEC & Rooms))
        tt_sec_df = pd.read_excel(timetable_file, sheet_name="Fullstck & CC (SEC & Rooms)", header=None)
        # Row 1 and 2 represent hierarchical headers. Row 3 onwards is data.
        # Column index mapping: 
        # Col 1: REGD.NO, Col 2: NAME, Col 7: Fullstack Section, Col 8: Fullstack Room, Col 9: CC Section, Col 10: CC Room
        tt_sec_data = tt_sec_df.iloc[3:].copy()
        
        # 3. Parse Timetable Faculty Details (Sheet: CC- Training Faculty)
        tt_fac_df = pd.read_excel(timetable_file, sheet_name="CC- Training Faculty", header=None)
        # Row 1 is headers: ['S. No', 'REGD.NO', 'Student Name', 'SEC', 'CRT ROOM', 'Time Slot', 'EMP ID', 'FACULTY NAME', 'Domain', 'Certification Name']
        tt_fac_headers = tt_fac_df.iloc[1].tolist()
        tt_fac_data = tt_fac_df.iloc[2:].copy()
        tt_fac_data.columns = tt_fac_headers
        
        # Helper to clean registration number into a standard 10-digit string
        def clean_reg_no(val):
            if pd.isna(val):
                return None
            s = str(val).strip()
            if s.endswith('.0'):
                s = s[:-2]
            return s if len(s) == 10 and s.isdigit() else None

        # Build attendance dictionary
        attendance_dict = {}
        for _, row in att_data.iterrows():
            reg_no = clean_reg_no(row.get('REGD.NO'))
            if reg_no:
                # Convert nan values to defaults
                def get_val(col, default=""):
                    val = row.get(col)
                    return default if pd.isna(val) else val
                
                # Fetch hourly status: columns index 8 to 15 (09:20-10:10 to 04:30-5:30)
                hours = [
                    '09:20-10:10', '10:10-11:00', '11:10-12:00', '12:00-12:50',
                    '01:50-02:40', '02:40-03:40', '03:50-04:30', '04:30-5:30'
                ]
                hourly_status = {}
                for hr in hours:
                    hourly_status[hr] = get_val(hr, "N/A")

                attendance_dict[reg_no] = {
                    "name": get_val('NAME'),
                    "branch": get_val('BRANCH'),
                    "dept": get_val('DEPT'),
                    "cluster": get_val('CLUSTER'),
                    "crt_sec": get_val('CRT SEC'),
                    "crt_room": get_val('CRT ROOM'),
                    "total_conducted": int(row.get('Total Conducted')) if pd.notna(row.get('Total Conducted')) else 0,
                    "total_attended": int(row.get('Total Attended')) if pd.notna(row.get('Total Attended')) else 0,
                    "attendance_pct": float(row.get('Att (%)')) if pd.notna(row.get('Att (%)')) else 0.0,
                    "hourly_attendance": hourly_status
                }

        # Build timetable sections dict
        tt_sec_dict = {}
        for _, row in tt_sec_data.iterrows():
            reg_no = clean_reg_no(row.iloc[1])
            if reg_no:
                tt_sec_dict[reg_no] = {
                    "fullstack_sec": str(row.iloc[7]).strip() if pd.notna(row.iloc[7]) else "N/A",
                    "fullstack_room": str(row.iloc[8]).strip() if pd.notna(row.iloc[8]) else "N/A",
                    "cc_sec": str(row.iloc[9]).strip() if pd.notna(row.iloc[9]) else "N/A",
                    "cc_room": str(row.iloc[10]).strip() if pd.notna(row.iloc[10]) else "N/A"
                }

        # Build faculty dict
        tt_fac_dict = {}
        for _, row in tt_fac_data.iterrows():
            reg_no = clean_reg_no(row.get('REGD.NO'))
            if reg_no:
                tt_fac_dict[reg_no] = {
                    "cc_fac_sec": str(row.get('SEC')).strip() if pd.notna(row.get('SEC')) else "N/A",
                    "cc_fac_room": str(row.get('CRT ROOM')).strip() if pd.notna(row.get('CRT ROOM')) else "N/A",
                    "cc_fac_timeslot": str(row.get('Time Slot')).strip() if pd.notna(row.get('Time Slot')) else "N/A",
                    "cc_fac_name": str(row.get('FACULTY NAME')).strip() if pd.notna(row.get('FACULTY NAME')) else "N/A",
                    "cc_fac_domain": str(row.get('Domain')).strip() if pd.notna(row.get('Domain')) else "N/A",
                    "cc_fac_certname": str(row.get('Certification Name')).strip() if pd.notna(row.get('Certification Name')) else "N/A"
                }

        # Merge databases
        all_reg_nos = set(attendance_dict.keys()) | set(tt_sec_dict.keys()) | set(tt_fac_dict.keys())
        
        for reg in all_reg_nos:
            att = attendance_dict.get(reg, {})
            sec = tt_sec_dict.get(reg, {})
            fac = tt_fac_dict.get(reg, {})
            
            # Formulate mock fees details based on registration number (deterministic)
            reg_int = int(reg) if reg.isdigit() else 0
            if reg_int % 5 == 0:
                tuition_total, tuition_paid = 160000, 150000
                crt_total, crt_paid = 15000, 13000
                hostel_total, hostel_paid = 90000, 90000
            elif reg_int % 5 == 1:
                tuition_total, tuition_paid = 160000, 160000
                crt_total, crt_paid = 15000, 15000
                hostel_total, hostel_paid = 90000, 90000
            elif reg_int % 5 == 2:
                tuition_total, tuition_paid = 160000, 140000
                crt_total, crt_paid = 15000, 10000
                hostel_total, hostel_paid = 90000, 80000
            elif reg_int % 5 == 3:
                tuition_total, tuition_paid = 160000, 160000
                crt_total, crt_paid = 15000, 15000
                hostel_total, hostel_paid = 0, 0 # Dayscholar
            else:
                tuition_total, tuition_paid = 160000, 160000
                crt_total, crt_paid = 15000, 12000
                hostel_total, hostel_paid = 90000, 90000

            fee_details = {
                "tuition": {"total": tuition_total, "paid": tuition_paid, "due": tuition_total - tuition_paid},
                "crt": {"total": crt_total, "paid": crt_paid, "due": crt_total - crt_paid},
                "hostel": {"total": hostel_total, "paid": hostel_paid, "due": hostel_total - hostel_paid},
                "total_due": (tuition_total - tuition_paid) + (crt_total - crt_paid) + (hostel_total - hostel_paid)
            }
            
            # Merge details
            name = att.get("name") or fac.get("cc_fac_name") or "Student"
            branch = att.get("branch") or "CSE"
            dept = att.get("dept") or "CSE"
            cluster = att.get("cluster") or "C1"

            STUDENT_DB[reg] = {
                "reg_no": reg,
                "name": name,
                "branch": branch,
                "dept": dept,
                "cluster": cluster,
                "attendance": att,
                "timetable": sec,
                "faculty": fac,
                "fees": fee_details
            }
            
        print(f"Excel database merged successfully! Total records: {len(STUDENT_DB)}")
    except Exception as e:
        print(f"Error parsing Excel files: {e}")
        import traceback
        traceback.print_exc()

# Extract 10-digit registration number from text
def extract_reg_no(text):
    match = re.search(r'\b(23000\d{5})\b', text)
    if match:
        return match.group(1)
    # Generic 10 digit fallback
    match_any = re.search(r'\b(\d{10})\b', text)
    if match_any:
        return match_any.group(1)
    return None

# Classify Query Intent (Heuristics + T5 LLM Fallback)
def get_query_intent(query):
    query_lower = query.lower()
    
    # Pre-checks using keyword heuristic (for maximum accuracy & low latency)
    if any(k in query_lower for k in ['attend', 'presence', 'absent', 'percent', 'pct', '%', 'conducted', 'attended']):
        return 'attendance'
    if any(k in query_lower for k in ['timetable', 'schedule', 'class', 'room', 'sec', 'slot', 'timing', 'when', 'where', 'faculty', 'teacher', 'instructor']):
        return 'timetable'
    if any(k in query_lower for k in ['fee', 'pay', 'due', 'balance', 'transaction', 'cost', 'payment', 'receipt']):
        return 'fees'
    if any(k in query_lower for k in ['intern', 'placement', 'drive', 'recruit', 'career', 'job', 'nvidia', 'company']):
        return 'internships'
    if any(k in query_lower for k in ['hi', 'hello', 'hey', 'greetings', 'who are you', 'help', 'thanks', 'thank you']):
        return 'general'
        
    # Transformer Fallback if keywords are ambiguous
    if model and tokenizer:
        try:
            prompt = (
                "Classify the student query into one of these categories: attendance, timetable, fees, internships, general.\n\n"
                "Query: \"what is my attendance?\"\nCategory: attendance\n\n"
                "Query: \"where is my room or section?\"\nCategory: timetable\n\n"
                "Query: \"how to pay my exam fees?\"\nCategory: fees\n\n"
                "Query: \"any updates on internship placements?\"\nCategory: internships\n\n"
                "Query: \"hello there\"\nCategory: general\n\n"
                f"Query: \"{query}\"\nCategory:"
            )
            inputs = tokenizer(prompt, return_tensors="pt")
            outputs = model.generate(**inputs, max_new_tokens=10)
            intent = tokenizer.decode(outputs[0], skip_special_tokens=True).strip().lower()
            if intent in ['attendance', 'timetable', 'fees', 'internships', 'general']:
                return intent
        except Exception as e:
            print(f"Error in T5 classification fallback: {e}")
            
    return 'general'

# Predefined internships database (rendered beautifully in frontend and conversational in backend)
INTERNSHIPS = [
    {
        "title": "NVIDIA Summer CRT Internship",
        "company": "NVIDIA",
        "domain": "Artificial Intelligence / Deep Learning",
        "eligibility": "Batch 2023-27 (AIDS & CSE), CGPA >= 8.0",
        "stipend": "Rs. 45,000 / Month",
        "location": "Bengaluru (Hybrid)",
        "deadline": "June 25, 2026",
        "apply_link": "https://cdc.klef.edu.in/portal/internships/nvidia"
    },
    {
        "title": "Microsoft App Development Intern",
        "company": "Microsoft",
        "domain": "Software Development / Cloud Computing",
        "eligibility": "Batch 2023-27 (All branches), CGPA >= 8.5, CRT Section S01-S05 preferred",
        "stipend": "Rs. 60,000 / Month",
        "location": "Hyderabad (On-site)",
        "deadline": "July 02, 2026",
        "apply_link": "https://cdc.klef.edu.in/portal/internships/microsoft"
    },
    {
        "title": "Cisco Systems Support Engineer",
        "company": "Cisco",
        "domain": "Networking & Security",
        "eligibility": "Batch 2023-27 (ECE & CSE), CGPA >= 7.5",
        "stipend": "Rs. 40,000 / Month",
        "location": "Bengaluru (On-site)",
        "deadline": "June 30, 2026",
        "apply_link": "https://cdc.klef.edu.in/portal/internships/cisco"
    }
]

# Generate bot response based on intent and student data
def generate_response(intent, reg_no, query):
    student = STUDENT_DB.get(reg_no) if reg_no else None
    
    if intent == 'attendance':
        if not reg_no:
            return {
                "reply": "I can certainly fetch your attendance details! Please provide your 10-digit Registration Number (e.g., 2300030045).",
                "need_reg_no": True
            }
        if not student:
            return {
                "reply": f"I couldn't find any student records for Registration Number **{reg_no}**. Please double-check the number.",
                "need_reg_no": True
            }
        
        att = student["attendance"]
        if not att:
            return {"reply": f"Sorry, attendance data is currently unavailable for Registration Number **{reg_no}**."}
        
        status_color = "🟢" if att['attendance_pct'] >= 75 else "🔴 (Below 75%)"
        reply = (
            f"### Attendance Report for **{student['name']}** ({reg_no})\n"
            f"- **Branch/Dept**: {student['branch']} ({student['dept']})\n"
            f"- **CRT Section**: {att['crt_sec']} | **CRT Room**: {att['crt_room']}\n"
            f"- **Total Classes Conducted**: {att['total_conducted']}\n"
            f"- **Total Classes Attended**: {att['total_attended']}\n"
            f"- **Overall Attendance Percentage**: **{att['attendance_pct']}%** {status_color}\n\n"
            "Here is your hour-by-hour attendance status for yesterday:\n"
        )
        for hour, status in att['hourly_attendance'].items():
            sym = "✅ Present" if status == 'P' else ("❌ Absent" if status == 'A' else "➖ N/A")
            reply += f"- **{hour}**: {sym}\n"
            
        return {"reply": reply, "data": student}

    elif intent == 'timetable':
        if not reg_no:
            return {
                "reply": "I'll check the CRT training timetable for you. Please provide your 10-digit Registration Number (e.g., 2300030045).",
                "need_reg_no": True
            }
        if not student:
            return {
                "reply": f"I couldn't find any timetable schedule for Registration Number **{reg_no}**. Please verify the number.",
                "need_reg_no": True
            }
        
        tt = student["timetable"]
        fac = student["faculty"]
        
        reply = f"### CRT Training Schedule for **{student['name']}** ({reg_no})\n"
        
        has_fullstack = tt.get("fullstack_sec") and tt.get("fullstack_sec") != "N/A"
        has_cc = tt.get("cc_sec") and tt.get("cc_sec") != "N/A"
        has_fac = fac.get("cc_fac_sec") and fac.get("cc_fac_sec") != "N/A"
        
        if has_fullstack:
            reply += (
                f"**1. Fullstack Training:**\n"
                f"- **Time Slot**: 9:20 AM - 11:00 AM & 1:50 PM - 3:35 PM\n"
                f"- **Section**: {tt['fullstack_sec']}\n"
                f"- **Room**: {tt['fullstack_room']}\n\n"
            )
        
        if has_cc or has_fac:
            reply += (
                f"**2. Coding & Certification (CC) Training:**\n"
                f"- **Time Slot**: {fac.get('cc_fac_timeslot', '11:10 AM - 12:50 PM & 3:50 PM - 5:30 PM')}\n"
                f"- **Section**: {tt.get('cc_sec', fac.get('cc_fac_sec', 'N/A'))}\n"
                f"- **Room**: {tt.get('cc_room', fac.get('cc_fac_room', 'N/A'))}\n"
                f"- **Faculty Instructor**: {fac.get('cc_fac_name', 'N/A')}\n"
                f"- **Training Domain**: {fac.get('cc_fac_domain', 'N/A')}\n"
                f"- **Certification Stream**: {fac.get('cc_fac_certname', 'N/A')}\n"
            )
            
        if not has_fullstack and not has_cc and not has_fac:
            reply += "No active classes or training timetable found for your profile today."
            
        return {"reply": reply, "data": student}

    elif intent == 'fees':
        if not reg_no:
            # General fees inquiry
            reply = (
                "### 💳 Fee Payment Guidelines\n"
                "You can pay your academic fees, hostel fees, and CRT training charges through the following modes:\n"
                "1. **ERP Student Portal**: Log in at [ERP KLEF](https://erp.klef.edu.in), head to the 'Finance' tab, select payment category, and pay using UPI, Card, or NetBanking.\n"
                "2. **Bank Challan**: Download the challan copy from ERP and pay at the campus SBI branch.\n\n"
                "**Standard Due Dates (Summer Term):**\n"
                "- CRT Training Fee: **June 20, 2026**\n"
                "- Hostel Term 1 Fee: **July 05, 2026**\n\n"
                "If you want to check your *personal* fee statement, please provide your **10-digit Registration Number**!"
            )
            return {"reply": reply}
        
        if not student:
            return {
                "reply": f"Registration Number **{reg_no}** is not in our database. Here is the general fee link: head to [ERP KLEF Finance](https://erp.klef.edu.in).",
                "need_reg_no": True
            }
            
        fees = student["fees"]
        reply = (
            f"### 💳 Fee Statement: **{student['name']}** ({reg_no})\n"
            f"- **Tuition Fee**: Total Rs. {fees['tuition']['total']:,} | Paid Rs. {fees['tuition']['paid']:,} | **Due: Rs. {fees['tuition']['due']:,}**\n"
            f"- **CRT Training Fee**: Total Rs. {fees['crt']['total']:,} | Paid Rs. {fees['crt']['paid']:,} | **Due: Rs. {fees['crt']['due']:,}**\n"
        )
        if fees['hostel']['total'] > 0:
            reply += f"- **Hostel Term 1 Fee**: Total Rs. {fees['hostel']['total']:,} | Paid Rs. {fees['hostel']['paid']:,} | **Due: Rs. {fees['hostel']['due']:,}**\n"
            
        status_symbol = "✅ All Dues Cleared" if fees['total_due'] == 0 else f"⚠️ Total Dues Pending: **Rs. {fees['total_due']:,}**"
        reply += f"\n**Status**: {status_symbol}\n"
        
        if fees['total_due'] > 0:
            reply += (
                f"\n**Next Due Date**: June 20, 2026\n"
                f"You can clear these dues immediately online via the student dashboard payment link."
            )
            
        return {"reply": reply, "data": student}

    elif intent == 'internships':
        # Internships are filtered nicely
        reply = "### 🚀 Active Internship Drives - 2023-27 Batch\n"
        
        # If student branch is known, customize message slightly
        if student:
            reply += f"Based on your profile (**{student['branch']}** department):\n\n"
            
        for idx, job in enumerate(INTERNSHIPS, 1):
            reply += (
                f"**{idx}. {job['title']} ({job['company']})**\n"
                f"- **Domain**: {job['domain']}\n"
                f"- **Eligibility**: {job['eligibility']}\n"
                f"- **Stipend**: **{job['stipend']}**\n"
                f"- **Location**: {job['location']}\n"
                f"- **Deadline**: {job['deadline']}\n"
                f"- [Apply via CDC Portal]({job['apply_link']})\n\n"
            )
            
        reply += "Make sure your CV is updated on the CDC portal before the application deadlines!"
        return {"reply": reply, "data": {"internships": INTERNSHIPS, "student": student}}

    else:
        # General / Greetings
        # Try a quick conversational response from LLM if loaded, else use fallback
        reply = "Hello! I am your AI Student Portal Assistant. I can help you with:\n" \
                "1. **Attendance details** (overall % and hourly breakdown)\n" \
                "2. **Class Timetable & Faculty details** (rooms, slots, and instructors)\n" \
                "3. **Fee Status & Due alerts**\n" \
                "4. **CDC Internship Announcements**\n\n" \
                "How can I assist you today? Please feel free to ask your question, or mention your registration number to load your profile."
                
        if model and tokenizer and len(query) > 5 and not any(x in query.lower() for x in ['hi', 'hello', 'hey', 'help']):
            try:
                # Ask T5 to answer general query concisely
                prompt = f"Provide a brief, helpful answer for a university student. Query: \"{query}\" Concise Answer:"
                inputs = tokenizer(prompt, return_tensors="pt")
                outputs = model.generate(**inputs, max_new_tokens=40)
                gen_text = tokenizer.decode(outputs[0], skip_special_tokens=True).strip()
                if len(gen_text) > 4 and "sexy" not in gen_text.lower() and "syncing" not in gen_text.lower():
                    reply = gen_text + "\n\nIs there anything else I can check, such as your attendance, timetable, fees, or internships?"
            except Exception:
                pass
                
        return {"reply": reply}

# Chat API Endpoint
@app.route('/api/chat', methods=['POST'])
def chat():
    req_data = request.get_json() or {}
    message = str(req_data.get('message') or '').strip()
    client_reg_no = str(req_data.get('reg_no') or '').strip()
    
    if not message:
        return jsonify({"error": "Empty message"}), 400
        
    # Step 1: Detect/Update registration number
    extracted = extract_reg_no(message)
    active_reg_no = extracted if extracted else client_reg_no
    
    # Validate registration number exists in database
    student_record = STUDENT_DB.get(active_reg_no)
    if active_reg_no and not student_record:
        # Check if active_reg_no has 10 digits
        if len(active_reg_no) == 10 and active_reg_no.isdigit():
            # Student not found
            pass
        else:
            # Invalid registration number structure
            active_reg_no = None

    # Step 2: Classify Intent
    intent = get_query_intent(message)
    
    # If the user input is exactly a registration number, and no intent is specified,
    # show their general dashboard data (attendance summary)
    if extracted and len(message.strip()) == 10:
        intent = 'attendance'
        
    # Step 3: Generate Response
    response_data = generate_response(intent, active_reg_no, message)
    
    # Assemble response
    result = {
        "reply": response_data.get("reply"),
        "intent": intent,
        "reg_no": active_reg_no if active_reg_no else None,
        "student_name": student_record["name"] if student_record else None,
        "need_reg_no": response_data.get("need_reg_no", False),
        "data": response_data.get("data", None)
    }
    
    return jsonify(result)

# Debug endpoint to inspect paths on Vercel
@app.route('/api/debug')
def debug_paths():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    att_path = os.path.join(base_dir, "attendance.xlsx")
    tt_path = os.path.join(base_dir, "timetable.xlsx")
    
    files = []
    if os.path.exists(base_dir):
        files = os.listdir(base_dir)
        
    parent_dir = os.path.dirname(base_dir)
    parent_files = []
    if os.path.exists(parent_dir):
        parent_files = os.listdir(parent_dir)
        
    return jsonify({
        "base_dir": base_dir,
        "parent_dir": parent_dir,
        "cwd": os.getcwd(),
        "files_in_base_dir": files,
        "files_in_parent_dir": parent_files,
        "attendance_exists": os.path.exists(att_path),
        "timetable_exists": os.path.exists(tt_path),
        "student_db_size": len(STUDENT_DB)
    })

# Serves UI index page
@app.route('/')
def home():
    return render_template('index.html')

# Initialize components on module load (required for WSGI/Serverless deployment like Vercel)
load_student_data()
init_llm()

if __name__ == '__main__':
    # Start local server
    app.run(host='0.0.0.0', port=5000, debug=True)
