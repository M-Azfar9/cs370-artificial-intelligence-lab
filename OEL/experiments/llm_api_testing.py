import os
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI

load_dotenv()

assert os.getenv("GOOGLE_API_KEY"), "GOOGLE_API_KEY not found in .env"

llm = ChatGoogleGenerativeAI(
    model="gemini-3.1-flash-lite",
    temperature=0,
)

response = llm.invoke("Prime number code in python")
print(response.content[0]["text"])