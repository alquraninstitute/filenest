"""FileNest classification engine — extension based, configurable."""
import os

# category name -> (destination folder, extensions)
DEFAULT_CATEGORIES = [
    ("CorelDRAW Files", "CDR", [".cdr"]),
    ("Photoshop Files", "PSD", [".psd", ".psb"]),
    ("EPS Files", "EPS", [".eps"]),
    ("Adobe Illustrator Files", "AI", [".ai"]),
    ("Vector Graphics", "Vector", [".svg", ".wmf", ".emf"]),
    ("InDesign Files", "InDesign", [".indd", ".idml"]),
    ("Image Files", "Images", [".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tif",
                                ".tiff", ".webp", ".ico", ".heic", ".heif", ".raw",
                                ".cr2", ".nef", ".arw", ".dng"]),
    ("PDF Files", "PDF", [".pdf"]),
    ("Office Documents", "Documents", [".doc", ".docx", ".xls", ".xlsx", ".ppt",
                                        ".pptx", ".odt", ".ods", ".odp", ".rtf", ".txt"]),
    ("Video Files", "Videos", [".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv",
                                ".webm", ".mpeg", ".mpg", ".3gp", ".m4v"]),
    ("Audio Files", "Audio", [".mp3", ".wav", ".aac", ".flac", ".ogg", ".m4a",
                               ".wma", ".opus"]),
    ("Compressed Files", "Archives", [".zip", ".rar", ".7z", ".tar", ".gz",
                                       ".bz2", ".xz", ".iso"]),
    ("Fonts", "Fonts", [".ttf", ".otf", ".woff", ".woff2"]),
    ("Programming Files", "Programming", [".py", ".js", ".ts", ".html", ".css",
                                           ".php", ".java", ".cpp", ".c", ".cs",
                                           ".json", ".xml", ".sql", ".jsx", ".tsx", ".vue"]),
    ("Applications and Executables", "Applications",
     [".exe", ".msi", ".dll", ".apk", ".bat", ".cmd", ".ps1"]),
]

OTHER_CATEGORY, OTHER_FOLDER = "Other and Unknown Files", "Other_Unknown"
NOEXT_CATEGORY, NOEXT_FOLDER = "No Extension Files", "No_Extension"


def extension_of(filename):
    """Actual extension, lower-case with dot; '' when none. Handles .tar.gz -> .gz,
    hidden files like .gitignore -> '' (no extension)."""
    name = os.path.basename(str(filename))
    if name.startswith(".") and name.count(".") == 1:
        return ""
    _, ext = os.path.splitext(name)
    return ext.lower()


def build_map(custom=None):
    """ext -> (category, folder). custom: {ext: (category, folder)} overrides defaults."""
    m = {}
    for category, folder, exts in DEFAULT_CATEGORIES:
        for e in exts:
            m[e] = (category, folder)
    if custom:
        for ext, pair in custom.items():
            e = ext.lower()
            if not e.startswith("."):
                e = "." + e
            m[e] = (pair[0], pair[1])
    return m


def classify(filename, custom=None, ext_map=None):
    """Return dict(ext, category, folder)."""
    ext = extension_of(filename)
    if not ext:
        return {"ext": "", "category": NOEXT_CATEGORY, "folder": NOEXT_FOLDER}
    m = ext_map if ext_map is not None else build_map(custom)
    category, folder = m.get(ext, (OTHER_CATEGORY, OTHER_FOLDER))
    return {"ext": ext, "category": category, "folder": folder}


def destination_folder(entry, structure="category"):
    """Folder name for an entry under category-wise or extension-wise structure."""
    if structure == "extension":
        ext = entry.get("ext") or extension_of(entry.get("name", ""))
        if not ext:
            return NOEXT_FOLDER
        return ext[1:].upper()
    return entry.get("folder") or classify(entry.get("name", ""))["folder"]
