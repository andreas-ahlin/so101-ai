"""The scripted tutoring session. The human steers the arm; the tutor acts as if it does.

quiet -> greeting -> find face -> "How are you doing today?" -> "What do you want to study today?"
-> (has textbook) find open book, wait 3 s -> "I have read your theory, where to begin?"
-> find paper, "write the question down" -> tutor until SOLVED -> find face -> "high five!" -> quiet.
"""
import re
import threading
import time

from .vlm import SYSTEM_TUTOR, strip_adjust

GREETING = re.compile(r"\b(hi|hello|hey|hej|hejsan|hallå|tjena|tjenare|yo|god (morgon|dag|kväll)|good (morning|afternoon|evening))\b", re.I)
YES = re.compile(r"\b(yes|yeah|yep|yup|sure|i do|i have|ja|jo|japp|jadå|absolut|visst)\b", re.I)
HAS_BOOK = re.compile(r"\b(text ?books?|books?|bok|boken|böcker|böckerna|lärobok(en)?|kursbok(en)?)\b", re.I)
LOOK_PHRASE = re.compile(r"(closer|better) look|adjust (my|the) (view|arm|camera)|re-?adjust|(närmare|bättre) titt|titta (närmare|bättre)|justera", re.I)
RELOOK = "(My view has changed. Look at the new view and continue helping with the question.)"

FACE_Q = "Is a person's face clearly visible in this image?"
BOOK_Q = "Is an open book showing pages of printed text visible in this image?"
PAPER_Q = ("Is there a sheet of paper, notepad or notebook page (blank, lined or with handwriting) that someone "
           "could write on visible anywhere in this image? It may be next to or partly under a printed book.")

PHRASES = {
    "how": {"en": "How are you doing today?", "sv": "Hur mår du idag?"},
    "study": {"en": "What do you want to study today?", "sv": "Vad vill du plugga idag?"},
    "bookq": {"en": "Do you have a textbook with you?", "sv": "Har du en lärobok med dig?"},
    "read": {"en": "Great, I have read your theory, where do you want to begin?",
             "sv": "Bra, jag har läst din teori. Var vill du börja?"},
    "write": {"en": "Please write the question down on your paper.",
              "sv": "Skriv ner frågan på ditt papper."},
    "five": {"en": "Good job, high five!", "sv": "Bra jobbat, high five!"},
}

POLL_SECONDS = 1.5
SEARCH_TIMEOUT = 90  # carry on anyway after this long, so the demo never stalls
BOOK_SETTLE_SECONDS = 3
ADJUST_WAIT_SECONDS = 6
MAX_AUTO_RETRIES = 2


class Session:
    def __init__(self, cam, tutor, io, stop, sleep=time.sleep, skip=None):
        """io needs: say(text), say_stream(pieces)->str, hear()->str (blocks, may return None on stop)."""
        self.cam, self.tutor, self.io, self.stop, self.sleep = cam, tutor, io, stop, sleep
        self.skip = skip or threading.Event()  # operator override: 'n' key moves past a search
        self.topic = self.start_point = ""

    def find(self, question, label, confirmations=1):
        """Wait (as the operator moves the arm) until the VLM sees `question`; True if seen."""
        t0, recent = time.time(), []
        print(f"[searching for {label}... press 'n' in the video window to skip]")
        while not self.stop.is_set() and time.time() - t0 < SEARCH_TIMEOUT:
            if self.skip.is_set():
                self.skip.clear()
                print(f"[skipped: {label}]")
                return True
            t = time.time()
            try:
                seen = self.tutor.sees(self.cam.frame(), question)
            except Exception as e:  # network hiccup: keep searching
                print(f"  {label}: error after {time.time() - t:.1f}s: {e}")
                self.sleep(POLL_SECONDS)
                continue
            print(f"  {label}: {'yes' if seen else 'no'} ({time.time() - t:.1f}s)")
            recent = (recent + [seen])[-3:]  # tolerate flicker: need `confirmations` hits in the last 3 checks
            if sum(recent) >= confirmations:
                return True
            self.sleep(POLL_SECONDS)
        print(f"[gave up searching for {label}, continuing]")
        return False

    def tr(self, key):
        return PHRASES[key][getattr(self.io, "lang", "en")]

    def wait_for(self, pattern):
        while not self.stop.is_set():
            text = self.io.hear()
            if text is None:
                return None
            if pattern.search(text):
                return text

    def answer(self, text):
        out = {}
        reply = self.io.say_stream(strip_adjust(self.tutor.stream(text, self.cam.frame()), out))
        looked = out.get("hint") or (LOOK_PHRASE.search(reply) and "adjust")
        return bool(out.get("solved")), bool(looked)

    def tutoring(self):
        self.tutor.system = (SYSTEM_TUTOR + f"\nContext: the student wants to study: {self.topic}. "
                             f"They chose to begin with: {self.start_point}.")
        while not self.stop.is_set():
            text = self.io.hear()
            if text is None:
                return
            solved, looked = self.answer(text)
            for _ in range(MAX_AUTO_RETRIES):
                if solved or not looked:
                    break
                self.sleep(ADJUST_WAIT_SECONDS)
                solved, looked = self.answer(RELOOK)
            if solved:
                return

    def run(self):
        if self.wait_for(GREETING) is None:                       # quiet until greeted
            return
        self.find(FACE_Q, "face", confirmations=2)                  # operator raises the camera
        self.io.say(self.tr("how"))
        if self.io.hear() is None:
            return
        self.io.say(self.tr("study"))
        asked = False
        while True:
            reply = self.io.hear()
            if reply is None:
                return
            self.topic = f"{self.topic} {reply}".strip()
            if HAS_BOOK.search(reply) or (asked and YES.search(reply)):
                break
            self.io.say(self.tr("bookq"))
            asked = True
        self.find(BOOK_Q, "open book")              # operator finds the open book
        self.sleep(BOOK_SETTLE_SECONDS)
        self.io.say(self.tr("read"))
        self.start_point = self.io.hear() or ""
        self.find(PAPER_Q, "paper", confirmations=2)                # operator finds the paper
        self.io.say(self.tr("write"))
        self.tutoring()
        if self.stop.is_set():
            return
        self.find(FACE_Q, "face", confirmations=2)                  # operator looks back up
        self.io.say(self.tr("five"))
