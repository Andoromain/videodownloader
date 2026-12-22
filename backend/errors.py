"""Traduit les erreurs techniques d'aria2 et de yt-dlp en causes lisibles."""
import re

UPDATE_HINT = "Outils, puis Moteur vidéo…, puis Mettre à jour"
_CAUSES = (
    (r"\bDRM\b", "vidéo protégée contre la copie (DRM)"),
    (r"impersonat", f"ce site exige le moteur complet : {UPDATE_HINT}"),
    (r"logged.?in|log ?in|sign in|cookies|account|private video",
     "cette vidéo demande un compte"),
    (r"unsupported url|no video formats|aucune vidéo",
     "aucune vidéo reconnue : lancez la lecture, puis réessayez"),
    (r"your country|geo.?restrict|your location",
     "vidéo indisponible dans votre pays"),
    (r"\b(401|403)\b|forbidden|authorization failed",
     "le site refuse le téléchargement"),
    (r"\b(404|410)\b|not found|unavailable|removed|deleted",
     "vidéo introuvable ou supprimée"),
    (r"\b429\b|too many requests", "trop de demandes : réessayez plus tard"),
    (r"timed? ?out|resolve|connection|unreachable|network",
     "site injoignable"),
    (r"control file|already exists|file .*exists",
     "un autre fichier du même nom existe déjà dans le dossier"),
    (r"no space|disk full|not enough disk", "disque plein"),
)
_USER = re.compile(r"(https?://)[^/?#\s]*@", re.I)
_QUERY = re.compile(r"(https?://[^\s?#]+)[?#]\S*", re.I)


def without_query(text):
    """Retire des adresses l'identifiant et la fin, où se trouvent les jetons."""
    return _QUERY.sub(r"\1", _USER.sub(r"\1", text))


def explain(text):
    """Cause lisible, suivie du message d'origine."""
    if not text:
        return ""
    detail = without_query(text)
    for pattern, cause in _CAUSES:
        if re.search(pattern, text, re.I):
            return f"{cause[0].upper()}{cause[1:]} ({detail})"
    return detail
