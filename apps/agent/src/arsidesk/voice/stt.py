from addisai import AddisAI, ulid
from dotenv import load_dotenv
import os
load_dotenv()  # Load environment variables from .env file

request_id = ulid()  # Save before sending audio
with AddisAI() as addis, open("audio.wav", "rb") as audio:
    result = addis.scribe.transcribe(
        audio=audio, backend="turbo", request_id=request_id,
    )
    print(result["text"])
    print(result["usage"]["credits_used"], result["usage"]["currency"])
    print(result["seconds"], result["compute_ms"])
    # After an interrupted response, recover this ID before retrying:
    # result = addis.scribe.recover(request_id)
