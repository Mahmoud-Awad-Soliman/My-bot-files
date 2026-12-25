import os
import asyncio
from telegram import Update
from telegram.ext import ApplicationBuilder, MessageHandler, ContextTypes, filters
from openai import AsyncOpenAI
from google import genai
from anthropic import AsyncAnthropic

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
OPENAI_KEY = os.getenv("OPENAI_API_KEY")
GEMINI_KEY = os.getenv("GEMINI_API_KEY")
CLAUDE_KEY = os.getenv("ANTHROPIC_API_KEY")

openai_client = AsyncOpenAI(api_key=OPENAI_KEY)
gemini_client = genai.Client(api_key=GEMINI_KEY)
claude_client = AsyncAnthropic(api_key=CLAUDE_KEY)

async def ask_ai(name, prompt):
    try:
        if name == "GPT":
            r = await openai_client.responses.create(
                model="gpt-4.1-mini",
                input=prompt
            )
            return r.output_text

        if name == "Gemini":
            r = await asyncio.to_thread(
                gemini_client.models.generate_content,
                model="gemini-2.5-flash",
                contents=prompt
            )
            return r.text

        if name == "Claude":
            r = await claude_client.messages.create(
                model="claude-3-5-haiku-latest",
                max_tokens=500,
                messages=[{"role": "user", "content": prompt}]
            )
            return r.content[0].text

    except Exception as e:
        return f"تعذر تشغيل {name}: {str(e)[:150]}"

async def handle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return

    question = update.message.text

    if question.startswith("/"):
        return

    await update.message.reply_text("🤖 جاري استدعاء مجلس الذكاء الاصطناعي...")

    for name in ["GPT", "Gemini", "Claude"]:
        answer = await ask_ai(name, question)
        await update.message.reply_text(f"🧠 {name}:\n{answer[:4000]}")

def main():
    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle))
    app.run_polling()

if __name__ == "__main__":
    main()
