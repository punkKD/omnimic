import os
import uuid

from Core.omnimics_error import OmnimicsError


# Saves uploaded images (pages, covers, cleaned pages) under a random name
# and returns the URL the app serves them from.
class UploadStorage:
    ALLOWED = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}
    URL_PREFIX = "/static/uploads"

    def __init__(self, folder: str) -> None:
        self.folder = folder

    # file: anything with .filename and .save(path), e.g. Flask's FileStorage
    def save(self, file) -> str:
        if file is None:
            raise OmnimicsError("Choose an image to upload.")
        ext = os.path.splitext(file.filename or "")[1].lower()
        if ext not in self.ALLOWED:
            raise OmnimicsError(f"Unsupported file type: {ext or 'none'}")
        os.makedirs(self.folder, exist_ok=True)
        name = f"{uuid.uuid4().hex}{ext}"
        file.save(os.path.join(self.folder, name))
        return f"{self.URL_PREFIX}/{name}"
