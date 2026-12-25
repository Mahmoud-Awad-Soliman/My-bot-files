import asyncio
import logging
import os

from anthropic import AsyncAnthropic
from google import genai
from google.genai import types
from openai import AsyncOpenAI
from telegram import Update
from telegram.ext import ApplicationBuilder, ContextTypes, MessageHandler, filters

# ===== الحدود (غيرها من هنا) =====
ROUNDS = 2              # 1 = رد بس، 2 = رد + تعليق واحد على الباقيين
MAX_TOKENS = 1500       # أقصى توكنز لكل رد (بتشمل تفكير الموديل)
MAX_CHARS = 1500        # أقصى طول للرد اللي يظهر في الجروب
TIMEOUT = 60            # أقصى انتظار لكل موديل بالثواني

OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-6-luna")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-haiku-5-5")

# اختياري: رقم الجروب بتاعك عشان محدش غيرك يصرف رصيدك
ALLOWED_CHAT_ID = os.getenv("ALLOWED_CHAT_ID")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)  # عشان التوكن ميظهرش في اللوج

clients = {}
busy_chats = set()


async def ask_gpt(prompt):
    r = await clients["GPT"].responses.create(
        model=OPENAI_MODEL, input=prompt, max_output_tokens=MAX_TOKENS
    )
    return r.output_text


async def ask_gemini(prompt):
    r = await clients["Gemini"].aio.models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(max_output_tokens=MAX_TOKENS),
    )
    return r.text


async def ask_claude(prompt):
    r = await clients["Claude"].messages.create(
        model=CLAUDE_MODEL,
        max_tokens=MAX_TOKENS,
        messages=[{"role": "user", "content": prompt}],
    )
    return "".join(b.text for b in r.content if b.type == "text")


ASK = {"GPT": ask_gpt, "Gemini": ask_gemini, "Claude": ask_claude}


def setup_clients():
    """يشغل بس الموديلات اللي مفتاحها موجود."""
    if key := os.getenv("OPENAI_API_KEY"):
        clients["GPT"] = AsyncOpenAI(api_key=key, max_retries=1)
    if key := os.getenv("GEMINI_API_KEY"):
        clients["Gemini"] = genai.Client(api_key=key)
    if key := os.getenv("ANTHROPIC_API_KEY"):
        clients["Claude"] = AsyncAnthropic(api_key=key, max_retries=1)


async def ask_ai(name, prompt):
    """بترجع (نجح ولا لأ، النص)."""
    try:
        text = await asyncio.wait_for(ASK[name](prompt), TIMEOUT)
        if not text:
            return False, f"{name} مردش بأي نص."
        return True, text[:MAX_CHARS]
    except Exception:
        logging.exception("فشل %s", name)
        return False, f"تعذر تشغيل {name}، شوف اللوج."


def build_prompt(name, question, transcript, round_number):
    base = (
        f"إنت {name} في جروب فيه موديلات ذكاء اصطناعي تانية. "
        "رد بنفس لغة السؤال وباختصار.\n\n"
        f"السؤال: {question}\n"
    )
    if transcript:
        base += "\nردود لحد دلوقتي:\n" + "\n\n".join(transcript) + "\n"
    if round_number > 1:
        base += "\nعلق مرة واحدة: صحح أو ضيف على ردود الباقيين من غير تكرار."
    return base


async def handle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    if not message or not message.text:
        return
    if message.from_user and message.from_user.is_bot:
        return  # منردش على بوتات عشان مفيش لوب
    chat_id = message.chat_id
    if ALLOWED_CHAT_ID and str(chat_id) != ALLOWED_CHAT_ID:
        return
    if chat_id in busy_chats:
        await message.reply_text("⏳ استنى لما النقاش الحالي يخلص وابعت تاني.")
        return

    busy_chats.add(chat_id)
    try:
        await message.reply_text("🤖 جاري استدعاء مجلس الذكاء الاصطناعي...")
        transcript = []
        names = list(clients)
        for round_number in range(1, ROUNDS + 1):
            for name in list(names):
                prompt = build_prompt(name, message.text, transcript, round_number)
                ok, answer = await ask_ai(name, prompt)
                if ok:
                    transcript.append(f"{name}: {answer}")
                else:
                    names.remove(name)  # اللي يفشل ميتناداش تاني في نفس السؤال
                await message.reply_text(f"🧠 {name}:\n{answer}")
            if len(names) < 2:
                break  # مفيش نقاش بموديل واحد
        await message.reply_text("✅ خلص النقاش.")
    finally:
        busy_chats.discard(chat_id)


def main():
    token = os.getenv("TELEGRAM_TOKEN")
    if not token:
        raise SystemExit("TELEGRAM_TOKEN مش موجود في متغيرات البيئة")
    setup_clients()
    if not clients:
        raise SystemExit("مفيش أي مفتاح موديل في متغيرات البيئة")

    app = ApplicationBuilder().token(token).concurrent_updates(True).build()
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle))
    logging.info("البوت شغال بالموديلات: %s", ", ".join(clients))
    app.run_polling()


if __name__ == "__main__":
    main()
