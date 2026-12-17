import os
from dotenv import load_dotenv
from groq import Groq

# Load API key
load_dotenv(override=True)

# Connect to Groq
client = Groq(
    api_key=os.getenv("GROQ_API_KEY")
)

# Test API connection
models = client.models.list()

print("Groq API connected successfully!")
print("Available models:", len(models.data))