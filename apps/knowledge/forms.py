from __future__ import annotations

from pathlib import Path

from django import forms
from django.conf import settings
from django.core.files.uploadedfile import UploadedFile

from apps.knowledge.models import KnowledgeBase

INPUT_CLASSES = (
    "w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 "
    "shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30"
)

# Cheap content sniffing so a renamed binary does not reach the parsers.
MAGIC_BYTES = {".pdf": b"%PDF", ".docx": b"PK\x03\x04"}


class KnowledgeBaseForm(forms.ModelForm):
    class Meta:
        model = KnowledgeBase
        fields = ["name", "description"]
        widgets = {
            "name": forms.TextInput(attrs={"class": INPUT_CLASSES, "placeholder": "e.g. Product handbook"}),
            "description": forms.Textarea(
                attrs={"class": INPUT_CLASSES, "rows": 2, "placeholder": "What is in this knowledge base?"}
            ),
        }


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    def __init__(self, *args, **kwargs) -> None:
        kwargs.setdefault("widget", MultipleFileInput())
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None) -> list[UploadedFile]:
        single = super().clean
        if isinstance(data, list | tuple):
            if not data:
                return [single(None, initial)]  # raises "This field is required."
            return [single(item, initial) for item in data]
        return [single(data, initial)]


def validate_upload(upload: UploadedFile) -> None:
    extension = Path(upload.name).suffix.lower()
    if extension not in settings.ALLOWED_UPLOAD_EXTENSIONS:
        allowed = ", ".join(settings.ALLOWED_UPLOAD_EXTENSIONS)
        raise forms.ValidationError(f"{upload.name}: unsupported type. Allowed: {allowed}.")
    if upload.size > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise forms.ValidationError(f"{upload.name}: larger than {settings.MAX_UPLOAD_MB} MB.")
    if upload.size == 0:
        raise forms.ValidationError(f"{upload.name}: the file is empty.")
    magic = MAGIC_BYTES.get(extension)
    if magic:
        head = upload.read(len(magic))
        upload.seek(0)
        if head != magic:
            raise forms.ValidationError(f"{upload.name}: the content does not look like a {extension} file.")


class UploadForm(forms.Form):
    files = MultipleFileField(
        widget=MultipleFileInput(attrs={"accept": ",".join(settings.ALLOWED_UPLOAD_EXTENSIONS)}),
    )

    def clean_files(self) -> list[UploadedFile]:
        files = self.cleaned_data["files"]
        if len(files) > 10:
            raise forms.ValidationError("Upload at most 10 files at a time.")
        errors = []
        for upload in files:
            try:
                validate_upload(upload)
            except forms.ValidationError as exc:
                errors.extend(exc.messages)
        if errors:
            raise forms.ValidationError(errors)
        return files


class UrlForm(forms.Form):
    url = forms.URLField(
        max_length=1000,
        assume_scheme="https",
        widget=forms.URLInput(attrs={"class": INPUT_CLASSES, "placeholder": "https://docs.example.com"}),
    )

    def clean_url(self) -> str:
        url = self.cleaned_data["url"]
        if not url.lower().startswith(("http://", "https://")):
            raise forms.ValidationError("Enter an http or https URL.")
        return url
