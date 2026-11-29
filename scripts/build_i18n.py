"""Build static/js/i18n.js: farmer-facing screen text in six languages.
English is the source; other languages are translated once with Sarvam (sarvam-translate:v1) and cached,
so pages load instantly. Run: python scripts/build_i18n.py"""
import json
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
env = dict(l.strip().split("=", 1) for l in (ROOT / ".env").read_text().splitlines() if "=" in l and not l.startswith("#"))
KEY = env["SARVAM_API_KEY"]
LANGS = {"te": "te-IN", "ta": "ta-IN", "bn": "bn-IN", "gu": "gu-IN", "hi": "hi-IN", "mr": "mr-IN", "kn": "kn-IN", "ml": "ml-IN", "pa": "pa-IN", "od": "od-IN"}
CACHE = ROOT / "data" / "i18n_cache.json"

EN = {
    "skip": "Skip to main content", "screen_reader": "Screen reader friendly", "text_size": "Text size", "language": "Language",
    "tagline": "Crop advice for salt-affected land", "notices": "Notices",
    "nav_home": "Home", "nav_advice": "Crop advice", "nav_ask": "Ask an officer", "nav_notices": "District notices",
    "nav_status": "Check reply", "nav_report": "Report harvest", "nav_login": "Officer login", "nav_method": "Data and method",
    "home_title": "Which crop will grow well, earn money and give good food on your salty land?",
    "btn_advice": "Get crop advice", "btn_ask": "Ask an officer", "btn_notices": "District notices",
    "fact1": "salt-affected land in India", "fact2": "produce lost every year on this land", "fact3": "projected by 2050",
    "staff_link": "Officer, planner or nutrition programme? Sign in",
    "choose_language": "Choose your language",
    "step": "Step", "step_language": "Language", "step_land": "Your land", "step_confirm": "Confirm", "step_advice": "Advice",
    "tap_speak": "Tap the microphone and say your village and what you grow",
    "listening": "Listening. Tap again to stop.", "thinking": "Understanding what you said", "understood": "Understood",
    "we_heard": "We heard", "or_choose": "Or choose yourself",
    "district": "District", "grows_now": "What do you grow now?", "season": "Season",
    "kharif": "Kharif (monsoon)", "rabi": "Rabi (winter)",
    "next": "Next", "back": "Back", "continue": "Continue",
    "is_this_right": "Is this right?", "yes_show": "Yes, show advice", "change": "Change",
    "land": "Land", "salt_level": "Salt level", "high": "High", "medium": "Medium", "low": "Low",
    "district_estimate": "district estimate",
    "best_crop": "Best crop for your land", "likely_profit": "likely profit per acre", "to": "to",
    "better_than_now": "Better than your current crop in {n} of 10 seasons",
    "seed": "Seed", "buyer": "Buyer", "now": "Now", "typical": "typical per acre",
    "listen": "Listen", "share": "Share", "why": "Why?", "why_title": "Why this advice",
    "other_options": "See other options", "hide_options": "Hide other options",
    "what_you_grow_now": "what you grow now", "ask_about": "Ask an officer about this",
    "SAFE": "Safe", "OKAY": "Okay", "RISKY": "Risky", "NO_DATA": "No data",
    "start_again": "Start again", "how_sure": "How sure we are",
    "ask_title": "Ask an officer", "record_question": "Tap to speak your question", "type_question": "Your question",
    "phone": "Mobile number", "consent_text": "I agree that the agriculture officer of my district can see my number and call me back.",
    "send": "Send question", "sent_title": "Question sent", "your_ref": "Your reference number",
    "keep_ref": "Keep this number. Use it with the last 4 digits of your mobile to see the reply.",
    "status_title": "Check your reply", "ref_code": "Reference number", "last4": "Last 4 digits of your mobile", "check": "Check",
    "no_reply_yet": "No reply yet. The officer will reply soon.", "officer_reply": "Officer's reply", "your_question": "Your question",
    "notices_title": "District notices", "no_notices": "No notices for this district right now.",
    "report_title": "Report your harvest", "crop": "Crop", "year": "Year", "yield_q": "Harvest (quintal per acre)",
    "problems": "Problems you faced", "prob_salt": "Salt damage", "prob_water_shortage": "Water shortage", "prob_flooding": "Flooding",
    "prob_disease": "Disease", "prob_pests": "Pests", "prob_low_price": "Low price", "prob_no_buyer": "No buyer", "prob_seed": "Seed problem",
    "submit": "Submit", "thanks_report": "Thank you. Your report helps check and improve the advice.",
    "audio_preparing": "Preparing audio", "voice_off": "Voice is not available right now. Please choose below.",
    "mic_blocked": "Microphone is blocked. Please choose below instead.", "error_generic": "Something went wrong. Try again.",
    "crop_rice": "Rice", "crop_csr_rice": "Salt-tolerant rice", "crop_wheat": "Wheat", "crop_barley": "Barley", "crop_jowar": "Jowar",
    "crop_mustard": "Mustard", "crop_cotton": "Cotton", "crop_quinoa": "Quinoa", "crop_salicornia": "Salicornia",
    "per_acre": "per acre", "no_profit_data": "No market price data, so profit cannot be worked out.",
    "footer_note": "Developed by Team RogueDevs, MJCET, for DATANYX'26. Independent project, not affiliated with the Government of India.",
    "see_satellite": "See your area from satellite", "satellite": "Satellite", "map": "Map",
    "state": "State", "use_location": "Use my location", "locating": "Finding your location", "location_off": "Location is off. Choose your state and district below.", "nearest_is": "Nearest covered district:", "may_not_fit": "Advice may not fit your land exactly.", "soil_test_optional": "Soil Health Card EC value (optional)", "soil_from_test": "from your soil test", "check_crop": "Check a crop you have in mind", "choose_crop": "Choose a crop",
    "all_risky": "Every crop looks risky on this land this season, mainly from too little water or high salt. Ask an officer before planting.",
    "services": "Services", "view_all": "View all", "coverage": "Districts covered", "your_land": "Your land", "filled_in": "We filled in:", "check_and_next": "Check the boxes and tap Next.",
    "say_again": "We could not find your district. We cover coastal districts of Andhra Pradesh, Tamil Nadu, West Bengal and Gujarat. Please choose below.",
    "choose_state": "Choose state", "choose_district": "Choose district", "choose_season": "Choose season",
    "need_district": "Choose your state and district.", "need_season": "Choose the season.", "need_crop": "Choose what you grow now.",
    "salt_in_soil": "Salt in your soil",
    "sal_c0": "Not salty", "sal_c1": "Slightly salty", "sal_c2": "Moderately salty", "sal_c3": "Strongly salty", "sal_c4": "Very strongly salty",
    "based_on": "Based on", "why_salty": "Why it is salty here",
    "crop_at_salt": "Your current crop at this salt", "of_normal_harvest": "of normal harvest",
    "add_soil_test": "Add your Soil Health Card value for an exact answer",
    "crops_vs_salt": "How each crop handles this salt", "salt_limit": "Salt limit", "half_lost_at": "Salt that halves the harvest",
    "salt_q": "Do you see white salt crust, crops dying in patches, or salty water on your land?", "salt_q_short": "Salt on land",
    "salt_card": "I have a Soil Health Card", "salt_yes": "Yes, I see salt", "salt_no": "No salt", "salt_unsure": "Not sure",
    "soil_card_value": "EC value on your Soil Health Card",
    "need_salt": "Tell us if you see salt on your land.", "need_soil": "Enter the EC value from your Soil Health Card.",
    "basis_yes": "You see salt signs. Usual salt on salty land in this district.",
    "basis_unsure": "Usual salt on salty land in this district. Your field may have less salt.",
    "basis_no": "No salt signs seen, so the soil is taken as low salt.",
    "salt_no_problem": "Salt is not a problem for your current crop on this land.", "other_choice": "Another crop you could grow",
    "ask_start": "Tap the button and tell me what you need: crop advice, a soil test, or a question for an officer.",
    "ask_start_advice": "Tap the green button and tell me your village, what you grow, the season, and if you see salt on your land.",
    "ask_intent": "How can I help you? You can ask for crop advice, book a soil test, or ask an officer a question.",
    "ask_offer_soil": "You do not have soil details. Shall I book an officer to visit your field and test the soil? Please say yes or no.",
    "ask_village": "What is the name of your village?", "ask_phone": "Please tell me your 10 digit mobile number.",
    "ask_confirm_phone": "I heard this number:", "ask_question": "Please tell me your question for the officer.",
    "ask_consent": "The agriculture officer of your district will see your number and call you. Do you agree?",
    "consent_no": "Okay. I will not share your number.", "consent_short": "Call back", "agreed": "Agreed",
    "go_status": "Opening your requests. Enter your reference number and the last 4 digits of your mobile.",
    "go_notices": "Here are the notices for your district.", "go_report": "Opening the harvest report.",
    "talk": "Speak", "speaking_tap": "Speaking. Tap to stop.", "sign_in": "Sign in", "all_india": "All India", "zone_green": "Green zone", "zone_salt_smart": "Salt-smart zone", "zone_blue_green": "Blue-Green zone",
    "zone_green_line": "Up to 4 dS/m: regular crops like rice, wheat and jowar grow well.",
    "zone_salt_smart_line": "4 to 8 dS/m: grow salt-tolerant varieties such as CSR rice, CS mustard, barley or cotton.",
    "zone_blue_green_line": "8 dS/m and above: salt-loving Salicornia, and seaweed with shrimp in brackish ponds.",
    "fw_title": "Freshwater saved", "fw_less": "less freshwater than regular rice", "fw_per_acre": "lakh litres saved per acre per season",
    "fw_split": "70% salt-tolerant rice and 30% Salicornia watered with sea or brackish water, compared with regular rice",
    "fw_note": "Seasonal crop water need from FAO; rain covers part of it.", "pond_title": "Seaweed and shrimp pond",
    "brackish_q": "Brackish or tidal creek water on my farm", "water_ec_label": "Water EC if you know it (dS/m)", "cyclone_prone": "Cyclone hazard", "stop_audio": "Stop", "done_talking": "Done", "talk_to_mitra": "Talk to Lavan Mitra", "download_pdf": "Download PDF", "next_steps": "Next steps",
    "pdf_disclaimer": "Advisory estimate from Lavan Mitra, not a Government of India document. Check with your agriculture officer before planting.",
    "fill_by_voice": "Tap and speak to fill this form", "shall_send": "Shall I send it?", "edit_then_send": "Okay. Change anything you want and press Send.",
    "ask_crop_report": "Which crop did you harvest?", "ask_yield": "How many quintals per acre did you harvest?", "langs_card": "Speak in 11 languages", "act_soil": "Book a soil test", "how_help": "What do you need?",
    "ask_district": "Which village or district is your land in?",
    "ask_crop": "Which crop do you grow now? Rice, cotton, jowar, wheat or mustard?",
    "ask_season": "Is this for the monsoon season or the winter season?",
    "ask_salt": "Do you see white salt crust, crops dying in patches, or salty water on your land? Or do you have a Soil Health Card?",
    "ask_soil": "What is the EC value written on your Soil Health Card?",
    "not_covered": "We cover coastal districts of Andhra Pradesh, Tamil Nadu, West Bengal and Gujarat. Which of these districts is nearest to your land?",
    "all_set": "Thank you. I have everything I need. Here is your advice.",
    "did_not_hear": "I could not hear that. Please speak again.",
    "tap_to_talk": "Tap to talk", "speaking": "Speaking", "your_details": "Your details", "show_advice": "Show advice", "choose_by_hand": "Choose by hand",
    "model_forecast": "Expected harvest in your district", "q_acre": "quintal per acre", "normal_land": "on land without salt",
    "at_your_salt": "at your salt level", "vs_state": "Compared with the state average", "model_error": "Usual model error",
    "model_data": "Past harvest records used", "try_salt": "Try another salt level", "harvest": "Harvest",
    "upload_card": "Upload Soil Health Card", "reading_card": "Reading your Soil Health Card", "card_read": "I read your Soil Health Card.",
    "req_title": "Get an official soil test", "req_btn": "Request a soil test", "village": "Village",
    "req_consent": "I agree that the agriculture officer of my district can see my number and call me to visit my field.",
    "req_sent": "Soil test requested", "st_requested": "Requested", "st_visit_scheduled": "Field visit fixed",
    "st_sample_collected": "Soil sample taken", "st_results_ready": "Results ready", "st_visit_on": "Visit date",
    "st_waiting": "The officer will call you to fix a visit. Results will appear here.", "soil_results": "Your soil test results",
    "use_results": "Use these results for crop advice", "officer_note": "Officer's advice",
    "strat_q": "How do you want to farm this season?", "strat_single": "One crop", "strat_multi": "Crop mix",
    "rot_q": "Also plan the next season", "plan_title": "Your cropping plan", "no_price_for": "No market price for",
    "nut_protein": "Protein", "nut_iron": "Iron", "nut_zinc": "Zinc", "nut_title": "Food from one acre",
    "nut_note": "Food from one acre: how many people's yearly need is met by one acre's harvest at your salt level.",
    "mkt_sure": "Sure buyer", "mkt_some": "Some buyers", "mkt_few": "Few buyers", "market": "Market",
    "multi_none": "No field-tested crop mix fits this season and this land. Growing one crop is the tested choice here.",
    "multi_less": "On this land the crop mix earns less than one crop. Choose the mix if you want more food from the same acre.",
    "fw_need": "Fresh water needed",
    "oil_title": "Oil quality", "oil_see": "See oil quality below", "soil_health": "Soil health", "not_measured": "Not measured",
    "ler_is": "Land equivalent ratio in the trial:", "trial_normal": "This trial was on normal soil, not on salt-affected land.",
    "rot_title": "Season after season", "rot_year": "Profit for the whole year per acre:",
    "nav_support": "Schemes and support", "sup_title": "Schemes and support", "sup_about": "About you (answer what you can)",
    "sup_land_q": "Whose land do you farm?", "land_own": "My family's land", "land_tenant": "Leased or shared land", "land_none": "No land",
    "sup_acres": "Land size (acres)", "sup_tax_q": "Did anyone in your family pay income tax last year?", "sup_govt_q": "Is anyone in your family a government employee or pensioner?",
    "ans_yes": "Yes", "ans_no": "No", "sup_group_q": "Are you", "grp_sc": "SC", "grp_st": "ST", "grp_woman": "A woman farmer", "grp_none": "None of these",
    "sup_soil_tested": "My soil has been tested", "choose_district": "Choose your district",
    "tab_schemes": "Government schemes", "tab_ngo": "NGO programmes", "tab_training": "Training and events",
    "st_may": "You may be eligible", "st_need": "Answer more to check", "st_not": "Not eligible by the rules",
    "av_open": "Applications open", "av_seasonal": "Apply before the season cut-off", "av_unknown": "Availability not confirmed", "av_closed": "Applications closed",
    "sup_why": "Why it fits you", "sup_tell": "Tell us:", "sup_blocks": "Why not:", "sup_details": "Eligibility, documents and how to apply",
    "sup_elig": "Who can apply", "sup_docs": "Documents", "sup_steps": "How to apply", "sup_apply": "Official website", "sup_visit": "Visit website",
    "sup_sources": "Sources", "sup_checked": "Last checked:", "sup_save": "Save", "sup_unsave": "Remove", "sup_track": "Application status",
    "trk_saved": "Saved", "trk_applied": "Applied", "trk_verified": "Eligibility verified by the office", "trk_approved": "Approved", "trk_rejected": "Rejected",
    "sup_my": "My saved schemes", "sup_device": "Saved on this phone only.",
    "sup_disclaimer": "This shows schemes you may be eligible for from your answers. Only the scheme office can confirm eligibility.",
    "sup_state_note": "State schemes are not listed yet: only central schemes that apply in every state.",
    "sup_none": "No verified programme found yet.", "sup_organiser": "Run by", "sup_dates": "Dates:", "sup_register": "How to join:",
    "crops_for_land": "Crops for your land", "top_profit": "Top profit", "cur_crop": "Current crop",
    "conf_high": "High", "conf_medium": "Medium", "conf_low": "Low",
    "price_msp": "MSP", "price_mandi": "mandi rate", "price_est": "estimated price", "price_market": "market price", "no_price_short": "No market price",
    "whatif_at": "Profits re-worked at {n} dS/m salt (what if).",
    "miss_land": "whose land you farm", "miss_income_tax": "income tax", "miss_govt_job": "government job or pension", "miss_district": "your district",
}


def translate(text: str, code: str, client: httpx.Client) -> str:
    for attempt in range(4):
        r = client.post("https://api.sarvam.ai/translate", headers={"api-subscription-key": KEY},
                        json={"input": text, "source_language_code": "en-IN", "target_language_code": code,
                              "model": "sarvam-translate:v1", "mode": "formal", "numerals_format": "international"})
        if r.status_code == 200:
            return r.json()["translated_text"]
        time.sleep(1.5 * (attempt + 1))
    print("failed", code, text[:40], r.status_code, r.text[:120], file=sys.stderr)
    return text


def main():
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    out = {"en": EN}
    with httpx.Client(timeout=30) as client:
        for lang, code in LANGS.items():
            out[lang] = {}
            for k, v in EN.items():
                ck = f"{lang}|{v}"
                if ck not in cache:
                    cache[ck] = translate(v.replace("{n}", "N"), code, client).replace("N", "{n}") if "{n}" in v else translate(v, code, client)
                out[lang][k] = cache[ck]
            print(lang, "done")
            CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=0), encoding="utf-8")
    OVERRIDES = {"ta": {"basis_no": "உப்பு அறிகுறிகள் எதுவும் தெரியவில்லை. மண்ணில் உப்பு குறைவு என்று எடுத்துக்கொள்ளப்பட்டது.", "SAFE": "பாதுகாப்பானது", "RISKY": "ஆபத்தானது", "OKAY": "பரவாயில்லை", "sal_c4": "மிக அதிக உப்புத்தன்மை"},
                 "te": {"nav_home": "హోమ్", "crop_rice": "వరి", "basis_no": "ఉప్పు గుర్తులు కనిపించలేదు. నేలలో ఉప్పు తక్కువగా ఉందని తీసుకున్నాం.", "sal_c0": "ఉప్పు లేదు", "sal_c1": "కొద్దిగా ఉప్పు", "sal_c2": "మధ్యస్థ ఉప్పు", "sal_c3": "ఎక్కువ ఉప్పు", "sal_c4": "చాలా ఎక్కువ ఉప్పు"},
                 "bn": {"basis_no": "লবণের কোনও চিহ্ন দেখা যায়নি। মাটিতে লবণ কম ধরা হয়েছে।", "sal_c0": "লবণাক্ত নয়", "sal_c1": "সামান্য লবণাক্ত", "sal_c2": "মাঝারি লবণাক্ত", "sal_c3": "বেশি লবণাক্ত", "sal_c4": "অত্যন্ত লবণাক্ত", "salt_in_soil": "আপনার মাটিতে লবণ", "crop_at_salt": "এই লবণে আপনার বর্তমান ফসল"},
                 "gu": {"basis_no": "મીઠાના કોઈ ચિહ્નો દેખાયા નથી. જમીનમાં મીઠું ઓછું ગણવામાં આવ્યું છે.", "sal_c3": "વધુ ખારું", "sal_c4": "અતિ ખારું"},
                 "hi": {"basis_no": "नमक के कोई निशान नहीं दिखे। मिट्टी में नमक कम माना गया है।", "sal_c3": "तेज़ नमकीन", "sal_c4": "अत्यधिक नमकीन"}}
    OVERRIDES.update({"kn": {"salt_no": "ಉಪ್ಪು ಇಲ್ಲ"}, "pa": {"salt_no": "ਲੂਣ ਨਹੀਂ"},
                      "ml": {"salt_no": "ഉപ്പില്ല", "basis_no": "ഉപ്പിന്റെ അടയാളങ്ങൾ കണ്ടില്ല, അതിനാൽ മണ്ണിൽ ഉപ്പ് കുറവാണെന്ന് കണക്കാക്കുന്നു."},
                      "od": {"basis_no": "ଲୁଣର କୌଣସି ଚିହ୍ନ ଦେଖାଯାଇନାହିଁ, ତେଣୁ ମାଟିରେ ଲୁଣ କମ୍ ବୋଲି ଧରାଯାଏ।"}})
    for k, v in out.get("od", {}).items():  # Odia output sometimes ends with a pipe instead of the danda
        if v.rstrip().endswith(" |"):
            out["od"][k] = v.rstrip()[:-2] + "।"
    for lang, kv in OVERRIDES.items():
        out[lang].update(kv)
    for lang in out:  # answer buttons read as short labels, not sentences
        for k in ("salt_card", "salt_yes", "salt_no", "salt_unsure", "act_soil", "nav_ask", "nav_status", "nav_advice", "nav_home", "nav_notices", "talk"):
            out[lang][k] = out[lang][k].rstrip(" .।")
    for lang in out:  # keep brand names and placeholders intact
        for k in ("SAFE", "OKAY", "RISKY", "NO_DATA"):
            out[lang].setdefault(k, EN[k])
    js = "window.I18N = " + json.dumps(out, ensure_ascii=False, indent=1) + ";\n"
    (ROOT / "static" / "js" / "i18n.js").write_text(js, encoding="utf-8")
    print("wrote static/js/i18n.js", sum(len(v) for v in out.values()), "strings")


if __name__ == "__main__":
    main()
