import importlib
import json
import os

from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Verify OCR Python packages, Tesseract binary and configured language data."

    def add_arguments(self, parser):
        parser.add_argument("--json", action="store_true", dest="as_json")

    def handle(self, *args, **options):
        configured = os.environ.get("NEXVERSE_OCR_LANG", "eng+ind").strip() or "eng"
        required_languages = sorted({part.strip() for part in configured.split("+") if part.strip()})
        report = {
            "ready": False,
            "configuredLanguages": required_languages,
            "pythonPackages": {"pypdfium2": False, "pytesseract": False},
            "tesseractAvailable": False,
            "tesseractVersion": None,
            "installedLanguages": [],
            "missingLanguages": required_languages[:],
            "error": None,
        }

        try:
            importlib.import_module("pypdfium2")
            report["pythonPackages"]["pypdfium2"] = True
            pytesseract = importlib.import_module("pytesseract")
            report["pythonPackages"]["pytesseract"] = True
            report["tesseractVersion"] = str(pytesseract.get_tesseract_version())
            report["tesseractAvailable"] = True
            installed = sorted(set(pytesseract.get_languages(config="")))
            report["installedLanguages"] = installed
            report["missingLanguages"] = sorted(set(required_languages) - set(installed))
        except Exception as exc:
            # Do not echo environment details or arbitrary subprocess diagnostics.
            report["error"] = exc.__class__.__name__

        report["ready"] = (
            all(report["pythonPackages"].values())
            and report["tesseractAvailable"]
            and not report["missingLanguages"]
        )
        if options["as_json"]:
            self.stdout.write(json.dumps(report, ensure_ascii=False, sort_keys=True))
        else:
            self.stdout.write("Nexverse OCR readiness")
            for key, value in report.items():
                self.stdout.write(f"{key}: {value}")

        if not report["ready"]:
            raise CommandError(
                "Nexverse OCR is not ready. Install the Python packages, Tesseract binary "
                "and every language pack configured in NEXVERSE_OCR_LANG."
            )
