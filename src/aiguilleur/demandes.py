"""Les demandes d'usagers, leur lecture et le résultat d'un tri."""

from __future__ import annotations

import csv
import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class Demande:
    id: str
    texte: str
    #: Annotations du corpus (absentes pour une demande à trier).
    service: str | None = None
    urgent: bool | None = None
    note: str = ""
    #: Jour de réception, s'il est connu : sert au calcul des délais.
    reception: date | None = None


@dataclass
class Tri:
    service: str
    urgent: bool
    #: Passage du message qui justifie le tri (vide si aucun n'a été vérifié).
    justification: str = ""
    #: Explication propre à la méthode (mots trouvés, voisins, correction…).
    detail: str = ""


class Trieur(Protocol):
    """Une méthode de tri : reçoit des demandes, rend un tri pour chacune."""

    nom: str

    def trier(self, demandes: list[Demande]) -> list[Tri]: ...


# ------------------------------------------------------------------- texte
def normaliser(texte: str) -> str:
    """Minuscules, sans accents ni ponctuation : « L'École ! » → « l ecole »."""
    texte = texte.casefold().replace("œ", "oe").replace("æ", "ae")
    texte = "".join(c for c in unicodedata.normalize("NFD", texte) if unicodedata.category(c) != "Mn")
    return " ".join(re.findall(r"[a-z0-9]+", texte))


def _motif(mot_cle: str) -> re.Pattern[str]:
    """« poubelle* » : tout mot qui commence par poubelle ; « bac » : le mot exact."""
    morceaux = []
    for mot in mot_cle.split():
        prefixe = mot.endswith("*")
        mot = re.escape(normaliser(mot.rstrip("*")))
        morceaux.append(mot + (r"[a-z0-9]*" if prefixe else ""))
    return re.compile(r"(?<![a-z0-9])" + r" ".join(morceaux) + r"(?![a-z0-9])")


_MOTIFS: dict[str, re.Pattern[str]] = {}


def trouve(texte_normalise: str, mot_cle: str) -> bool:
    if mot_cle not in _MOTIFS:
        _MOTIFS[mot_cle] = _motif(mot_cle)
    return bool(_MOTIFS[mot_cle].search(texte_normalise))


# ------------------------------------------------------------------ lecture
def lire_demandes(chemin: str | Path) -> list[Demande]:
    """Lit un fichier JSONL (une demande par ligne) ou CSV (colonne « texte »,
    colonnes « id » et « reception » (AAAA-MM-JJ) facultatives ; séparateur
    virgule, point-virgule ou tabulation)."""
    chemin = Path(chemin)
    contenu = chemin.read_text(encoding="utf-8-sig")
    if chemin.suffix.lower() == ".jsonl":
        lignes = [json.loads(ligne) for ligne in contenu.splitlines() if ligne.strip()]
    elif chemin.suffix.lower() == ".csv":
        dialecte = csv.Sniffer().sniff(contenu[:4096], delimiters=",;\t")
        lignes = list(csv.DictReader(contenu.splitlines(), dialect=dialecte))
        if lignes and "texte" not in lignes[0]:
            raise ValueError(f"{chemin} : colonne « texte » absente")
    else:
        raise ValueError(f"{chemin} : format non pris en charge (JSONL ou CSV)")
    demandes = []
    for numero, ligne in enumerate(lignes, start=1):
        urgent = ligne.get("urgent")
        if isinstance(urgent, str):
            urgent = urgent.strip().lower() in {"1", "oui", "true", "vrai"} if urgent.strip() else None
        demandes.append(Demande(
            id=str(ligne.get("id") or numero),
            texte=ligne["texte"].strip(),
            service=ligne.get("service") or None,
            urgent=urgent,
            note=ligne.get("note") or "",
            reception=date.fromisoformat(ligne["reception"]) if ligne.get("reception") else None,
        ))
    return demandes
