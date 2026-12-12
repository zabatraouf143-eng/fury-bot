import random
from flask import Flask, request, jsonify, render_template_string

CLAIM_PAGE_HTML = """
<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>الحصول على كود النقاط</title>
  <style>
    body { font-family: Tahoma, Arial, sans-serif; background: #111827; color: #f9fafb; display: flex; justify-content: center; align-items: center; min-height: 100vh; margin: 0; }
    .card { background: #1f2937; padding: 24px; border-radius: 14px; width: 92%; max-width: 380px; text-align: center; box-shadow: 0 10px 25px rgba(0,0,0,0.4); }
    input { width: 100%; padding: 12px; margin: 14px 0; border-radius: 8px; border: 1px solid #374151; background: #111827; color: #fff; font-size: 16px; box-sizing: border-box; text-align: center; }
    button { width: 100%; padding: 12px; border: none; border-radius: 8px; background: #2563eb; color: #fff; font-size: 16px; cursor: pointer; }
    button:hover { background: #1d4ed8; }
    .code-box { margin-top: 16px; padding: 12px; background: #064e3b; border-radius: 8px; font-size: 18px; font-weight: bold; color: #a7f3d0; user-select: all; }
    .err { margin-top: 12px; color: #fca5a5; font-size: 14px; }
  </style>
</head>
<body>
  <div class="card">
    <h3>🔐 تأكيد آيدي حساب البوت</h3>
    <p>أدخل آيدي حسابك في البوت للحصول على الكود الخاص بك:</p>
    <input id="uidInput" type="number" placeholder="مثال: 123456789" />
    <button onclick="requestCode()">طلب الكود من البوت</button>
    <div id="result"></div>
  </div>
  <script>
    const params = new URLSearchParams(window.location.search);
    const slot = params.get("slot") || "link_1";
    async function requestCode() {
      const uid = document.getElementById("uidInput").value.trim();
      const resBox = document.getElementById("result");
      if (!uid) { resBox.innerHTML = '<div class="err">الرجاء إدخال الآيدي أولاً.</div>'; return; }
      resBox.innerHTML = "جاري طلب الكود...";
      try {
        const r = await fetch("/api/issue-code", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ user_id: Number(uid), slot_key: slot })
        });
        const data = await r.json();
        if (!r.ok) {
          resBox.innerHTML = '<div class="err">' + (data.error || "حدث خطأ") + '</div>';
          return;
        }
        resBox.innerHTML = '<div class="code-box">' + data.code + '</div><p>انسخ الكود وأرسله إلى البوت لأخذ 10 نقاط.</p>';
      } catch (e) {
        resBox.innerHTML = '<div class="err">تعذر الاتصال بالخادم.</div>';
      }
    }
  </script>
</body>
</html>
"""


def create_web_app(cursor, current_day_key, user_states):
    web_app = Flask(__name__)

    @web_app.route("/")
    def home():
        return "Bot is alive!"

    @web_app.route("/claim")
    def claim_page():
        return render_template_string(CLAIM_PAGE_HTML)

    @web_app.route("/api/issue-code", methods=["POST"])
    def api_issue_code():
        payload = request.get_json(silent=True) or {}
        slot_key = payload.get("slot_key", "link_1")
        try:
            uid = int(payload.get("user_id"))
        except (TypeError, ValueError):
            return jsonify({"error": "الآيدي غير صالح"}), 400

        today = current_day_key()
        cursor.execute("SELECT user_id FROM users WHERE user_id = ?", (uid,))
        if not cursor.fetchone():
            return jsonify({"error": "هذا الآيدي غير مسجل في البوت، اضغط /start في البوت أولاً"}), 404

        cursor.execute(
            "SELECT code FROM link_claims WHERE user_id = ? AND slot_key = ? AND claim_date = ?",
            (uid, slot_key, today),
        )
        existing = cursor.fetchone()
        if existing:
            return jsonify({"code": existing[0]})

        code = f"CODE-{random.randint(100000, 999999)}"
        user_states[uid] = {
            "step": "waiting_code_submit",
            "slot_key": slot_key,
            "generated_code": code,
        }
        return jsonify({"code": code})

    return web_app
  
