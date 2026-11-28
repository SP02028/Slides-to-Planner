import os
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from .config import settings

SCOPES = [
    "https://www.googleapis.com/auth/presentations.readonly",
    "https://www.googleapis.com/auth/drive.metadata.readonly",
]
TOKEN_PATH = "google_token.json"

def _credentials():
    creds = None
    if os.path.exists(TOKEN_PATH):
        creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(settings.google_client_secrets, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(TOKEN_PATH, "w") as f:
            f.write(creds.to_json())
    return creds

_creds = None
def _service(name, version):
    global _creds
    if _creds is None:
        _creds = _credentials()
    return build(name, version, credentials=_creds, cache_discovery=False)

def deck_modified_time(file_id):
    drive = _service("drive", "v3")
    meta = drive.files().get(fileId=file_id, fields="name,modifiedTime").execute()
    return meta["name"], meta["modifiedTime"]

def _text_from_elements(elements):
    """Collect text from text boxes and tables."""
  #REALLY clumsy, if you can optimize this go ahead.
    out = []
    for el in elements or []:
        if "shape" in el and "text" in el["shape"]:
            for te in el["shape"]["text"].get("textElements", []):
                if "textRun" in te:
                    out.append(te["textRun"]["content"])
        if "table" in el:
            for row in el["table"]["tableRows"]:
                for cell in row["tableCells"]:
                    out.append(_text_from_elements(cell.get("text", {}).get("textElements") and
                                                   [{"shape": {"text": cell["text"]}}] or []))
    return "".join(out)

def _speaker_notes(slide):
    notes_page = slide.get("slideProperties", {}).get("notesPage", {})
    parts = []
    for el in notes_page.get("pageElements", []):
        shape = el.get("shape", {})
        if shape.get("placeholder", {}).get("type") == "BODY":
            parts.append(_text_from_elements([el]))
    return "".join(parts)

def read_deck(file_id):
    """Return a list of {slide_no, text, notes} for each slide."""
    slides_svc = _service("slides", "v1")
    pres = slides_svc.presentations().get(presentationId=file_id).execute()
    result = []
    for i, slide in enumerate(pres.get("slides", []), start=1):
        result.append({
            "slide_no": i,
            "text": _text_from_elements(slide.get("pageElements", [])).strip(),
            "notes": _speaker_notes(slide).strip(),
        })
    return result
