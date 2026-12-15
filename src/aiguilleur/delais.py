"""Les délais, calculés par le code.

Une démarche dont le délai expire dans les deux jours est urgente. Un petit
modèle de langue lit bien le message, mais compte mal les jours : il ne voit
pas que « née samedi », écrit un mercredi, laisse un jour pour déclarer la
naissance. Ce module fait ce calcul, sans modèle :

1. il cherche le jour où le message est écrit (« ce jeudi 10 décembre »,
   « nous sommes mercredi », « demain vendredi »), ou prend la date de
   réception si on la lui donne ;
2. il relève les **échéances écrites** dans le message (« les inscriptions
   ferment demain à midi ») ;
3. il applique les **délais légaux** de :data:`DELAIS_LEGAUX` aux faits datés
   du message (naissance, affichage d'un permis, concession échue…).

Il ne peut qu'ajouter une urgence, jamais en retirer une, et il en donne le
motif, avec la date trouvée. Sans date de réception ni jour écrit dans le
message, seules les expressions relatives (« demain », « sous 48 heures »)
sont utilisables : « vendredi » ne dit pas combien de jours il reste.
"""

from __future__ import annotations

import calendar
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, timedelta

from .demandes import Demande, Tri, Trieur

#: Une démarche est urgente si son délai expire dans ce nombre de jours.
JOURS_URGENCE = 2

JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MOIS = ("janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout", "septembre", "octobre",
        "novembre", "decembre")
NOMBRES = {"un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8,
           "neuf": 9, "dix": 10, "onze": 11, "douze": 12, "quinze": 15, "vingt": 20, "trente": 30}

_JOUR = "|".join(JOURS)
_MOIS = "|".join(MOIS)
_NOMBRE = r"\d{1,3}|" + "|".join(NOMBRES)
_UNITE = r"heures?|h|jours?|semaines?|mois|ans?|annees?"

#: « jeudi 10 décembre 2026 », « 10/12/2026 ».
_ABSOLUE = re.compile(
    rf"\b(?:(?P<jour>{_JOUR})\s+)?(?P<quantieme>\d{{1,2}})(?:er)?\s+(?P<mois>{_MOIS})(?:\s+(?P<annee>\d{{4}}))?\b"
    r"|\b(?P<q2>\d{1,2})/(?P<m2>\d{1,2})(?:/(?P<a2>\d{4}|\d{2}))?\b(?!/)"
)
#: « jeudi 17 », « avant le 17 » : un quantième seul, suivi de rien qui en ferait une adresse ou une quantité.
_QUANTIEME = re.compile(
    rf"\b(?:{_JOUR}|le|au)\s+(?P<quantieme>\d{{1,2}})(?=\s*(?:[,.;:!?)]|$|\b(?:au soir|a \d|matin|midi|soir|inclus|ou|et"
    r"|car|mais|sinon|pour|dernier delai)\b))"
)
_SEMAINE = re.compile(rf"\b(?P<jour>{_JOUR})\b(?:\s+(?P<sens>dernier|passe|prochain))?")
_RELATIVES = (
    (re.compile(r"\bapres[- ]demain\b"), 2),
    (re.compile(r"(?<!apres[- ])\bdemain\b"), 1),
    (re.compile(r"\baujourd'?\s?hui\b|\bce (?:soir|matin|midi|jour)\b|\bcet apres[- ]midi\b|\bcette nuit\b"), 0),
    (re.compile(r"\bavant[- ]hier\b"), -2),
    (re.compile(r"(?<!avant[- ])\bhier\b"), -1),
)
_ECART = re.compile(
    rf"\b(?P<mot>il y a|voila|depuis|dans|sous|d'ici)\s+(?:les\s+)?(?:environ\s+)?(?P<n>{_NOMBRE})\s*(?P<u>{_UNITE})\b"
)


#: Ce qui précède la date du jour : « nous sommes le », « je vous écris ce ».
_ICI = re.compile(
    r"(?:nous sommes|on est|aujourd'?\s?hui|\bce|ecris|ecrit|date du jour)\W{0,3}(?:le|ce|ce matin|ce soir)?\W{0,3}$"
)


@dataclass(frozen=True)
class DateLue:
    """Une date du message : où elle est écrite, et quel jour c'est."""

    debut: int
    fin: int
    jour: date


@dataclass(frozen=True)
class Delai:
    """Une échéance proche : sa date, les jours restants, et d'où elle vient."""

    echeance: date
    restant: int
    motif: str


@dataclass(frozen=True)
class DelaiLegal:
    """Un délai fixé par la loi, compté à partir d'un fait daté du message."""

    nom: str
    #: Le fait qui ouvre le délai, dans la même phrase que sa date.
    fait: str
    nombre: int
    unite: str  # « jours », « jours ouvrés », « mois », « ans », « fin de mois »
    #: Mots qui doivent aussi figurer dans le message, et mots qui écartent la règle.
    contexte: str = ""
    sauf: str = ""
    #: L'échéance tombe un samedi, un dimanche ou un jour férié : jour ouvrable suivant.
    report: bool = False
    source: str = ""


DELAIS_LEGAUX: tuple[DelaiLegal, ...] = (
    DelaiLegal(
        "déclaration de naissance", r"\bnees?\b|\bnaissance\b|\baccouch", 5, "jours",
        sauf=r"deja (?:ete )?declaree?|(?:a|avons|ai) (?:bien )?(?:ete )?declaree?\b|declaration (?:a ete |est )?faite",
        report=True, source="service-public.fr, F961",
    ),
    DelaiLegal(
        "recours contre une autorisation d'urbanisme", r"affich|panneau", 2, "mois",
        contexte=r"permis|declaration prealable|autorisation d'urbanisme", source="service-public.fr, F1988",
    ),
    DelaiLegal(
        "renouvellement d'une concession funéraire", r"echeance|expir|echue?|\bterme\b|\bfin\b", 2, "ans",
        contexte=r"concession", source="service-public.fr, F31001",
    ),
    DelaiLegal(
        "inscription scolaire après un déménagement", r"demenag|emmenag|install|arrive", 8, "jours",
        contexte=r"ecole|maternelle|elementaire|scolar", source="service-public.fr, F1881",
    ),
    DelaiLegal(
        "contestation d'un refus d'inscription électorale", r"refus|radi|notifi|courrier|lettre|recu", 5, "jours",
        contexte=r"listes? electorales?", source="service-public.fr, F34809",
    ),
    DelaiLegal(
        "recensement citoyen", r"\b(?:16|seize) ans\b|anniversaire", 3, "fin de mois",
        contexte=r"recense", source="service-public.fr, F870",
    ),
    DelaiLegal(
        "reprise d'un animal en fourrière", r"fourriere|captur|ramass|recuper|emmen", 8, "jours ouvrés",
        contexte=r"fourriere.*(?:chien|chat|animal)|(?:chien|chat|animal).*fourriere",
        source="service-public.fr, F32338",
    ),
    DelaiLegal(
        "pièces manquantes d'un dossier d'urbanisme", r"courrier|lettre|recu|demande|notifi", 3, "mois",
        contexte=r"pieces? (?:manquantes?|complementaires?)|completer", source="service-public.fr, F1986",
    ),
    DelaiLegal(
        "paiement ou contestation d'une amende", r"amende|avis|contravention|proces[- ]verbal|\bpv\b", 45, "jours",
        contexte=r"amende|contravention", source="service-public.fr, F31963",
    ),
    DelaiLegal(
        "recours contre une décision", r"decision|refus|notifi|courrier|lettre|arrete\b", 2, "mois",
        contexte=r"recours|contest", sauf=r"listes? electorales?",
        source="code de justice administrative, art. R. 421-1",
    ),
)

#: Ce qui fait d'une date une échéance.
_ECHEANCE = re.compile(
    r"date limite|dernier delai|dernier jour|derniers jours|\bdelai|\bexpir|\becheance|\bclotur|au plus tard"
    r"|prend fin|se termin|arrive a terme|forclusion|\bexpuls|huissier|commissaire de justice"
)
_FERMETURE = re.compile(r"\bferm(?:e|ent|eront|era)\b")
_OBJET_FERMETURE = re.compile(r"inscri|candidatur|depot|dossier|demande|reserv|appel|plateforme|formulaire|liste")
#: « avant demain », « jusqu'à vendredi » : une échéance si la phrase parle d'une démarche.
_BORNE = re.compile(r"(?:\bavant|\bjusqu'?\s?(?:a|au)|\bd'ici|\bpour|\bsous)\s*(?:le|la|ce|a|au)?\s*$")
_DEMARCHE = re.compile(
    r"inscri|dossier|document|papier|piece|attestation|certificat|justificatif|formulaire|\bacte\b|extrait|autorisation"
    r"|demande|declar|signer|rendre|remettre|deposer|renvoyer|fournir|payer|regler|candidat|renouvel|contest|recours"
)
_HORAIRES = re.compile(r"a quelle heure|horaires?|\bouverte?s?\b|\bouvre")
#: Un départ ou une cérémonie tout proches, et un document qui manque.
_EVENEMENT = re.compile(
    r"\bvol\b|\bavion|billet|\bdepart|\bpars\b|\bpart(?:ons|ent|ir|ez)?\b|voyage|decoll|embarqu|mariage|\bmari(?:e|ons|ent)\b"
    r"|examen|concours|audience|notaire|obseques|enterrement|inhum"
)
_PIECE = re.compile(
    r"passeport|carte d'identite|carte nationale|\bcni\b|\bactes?\b|extrait|livret|attestation|autorisation|document"
    r"|papiers?\b|justificatif|certificat|procuration"
)
_MANQUE = re.compile(
    r"expir|perime|perdu|vole|pas (?:encore )?(?:ete )?(?:recu|arriv|pret)|toujours pas|manque|besoin|il (?:me|nous|lui) faut"
    r"|sans\b|date de plus|plus valable|plus valide|refus"
)


# ------------------------------------------------------------------- dates
def _plat(texte: str) -> str:
    """Minuscules sans accents, ponctuation gardée : « jusqu'à » → « jusqu'a ».
    « né » devient « nee », pour ne pas se confondre avec la négation « ne »."""
    texte = texte.casefold().replace("’", "'").replace("œ", "oe").replace(" ", " ").replace(" ", " ")
    texte = re.sub(r"\bné(s?)\b", r"nee\1", unicodedata.normalize("NFC", texte))
    return "".join(c for c in unicodedata.normalize("NFD", texte) if unicodedata.category(c) != "Mn")


def _plus_mois(jour: date, mois: int) -> date:
    total = jour.year * 12 + jour.month - 1 + mois
    annee, mois = divmod(total, 12)
    return date(annee, mois + 1, min(jour.day, calendar.monthrange(annee, mois + 1)[1]))


def _paques(annee: int) -> date:
    """Dimanche de Pâques (calendrier grégorien, méthode de Meeus)."""
    a, b, c = annee % 19, annee // 100, annee % 100
    d, e = divmod(b, 4)
    h = (19 * a + b - d - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    i, k = divmod(c, 4)
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    mois, jour = divmod(h + m - 7 * n + 114, 31)
    return date(annee, mois, jour + 1)


def est_ouvrable(jour: date) -> bool:
    """Ni samedi, ni dimanche, ni jour férié national."""
    fixes = {(1, 1), (5, 1), (5, 8), (7, 14), (8, 15), (11, 1), (11, 11), (12, 25)}
    mobiles = {_paques(jour.year) + timedelta(days=n) for n in (1, 39, 50)}
    return jour.weekday() < 5 and (jour.month, jour.day) not in fixes and jour not in mobiles


def _date(annee: int, mois: int, jour: int) -> date | None:
    try:
        return date(annee, mois, jour)
    except ValueError:
        return None


def _lire_absolue(m: re.Match[str], repere: date) -> date | None:
    """L'année manquante est celle qui met la date au plus près du repère, en
    respectant le jour de la semaine s'il est écrit."""
    if m["quantieme"]:
        quantieme, mois, annee = int(m["quantieme"]), MOIS.index(m["mois"]) + 1, m["annee"]
    else:
        quantieme, mois, annee = int(m["q2"]), int(m["m2"]), m["a2"]
    if annee:
        return _date(int(annee) + (2000 if len(annee) == 2 else 0), mois, quantieme)
    candidates = [d for a in range(repere.year - 1, repere.year + 2) if (d := _date(a, mois, quantieme))]
    if m["jour"]:
        candidates = [d for d in candidates if d.weekday() == JOURS.index(m["jour"])] or candidates
    return min(candidates, key=lambda d: abs(d - repere), default=None)


def _nombre(texte: str) -> int:
    return int(texte) if texte.isdigit() else NOMBRES[texte]


def jour_du_message(texte: str, repere: date) -> tuple[date | None, bool]:
    """Le jour où le message est écrit, d'après lui-même, et s'il est connu
    au quantième près. ``(un mercredi, False)`` : on ne connaît que le jour de
    la semaine, ce qui suffit pour compter jusqu'à vendredi."""
    plat = _plat(texte)
    for m in _ABSOLUE.finditer(plat):
        if not m["quantieme"]:
            continue
        avant = plat[max(0, m.start() - 40) : m.start()]
        jour = _lire_absolue(m, repere)
        if jour is None:
            continue
        if _ICI.search(avant):
            return jour, True
        for motif, ecart in _RELATIVES:
            if re.search(rf"(?:{motif.pattern})(?: (?:soir|matin|midi|apres-midi))?\W{{0,3}}(?:le )?$", avant):
                return jour - timedelta(days=ecart), True
    # « Nous sommes mardi 15 », sans le mois : le mardi 15 le plus proche du repère.
    m_jour = re.search(rf"(?:nous sommes|on est)(?: deja)? (?:le |ce )?({_JOUR}) (\d{{1,2}})\b(?! ?h|/|:\d)", plat)
    if m_jour:
        possibles = [d for n in range(-6, 7) if (p := _plus_mois(repere.replace(day=1), n))
                     and (d := _date(p.year, p.month, int(m_jour.group(2)))) and d.weekday() == JOURS.index(m_jour.group(1))]
        if possibles:
            return min(possibles, key=lambda d: abs(d - repere)), True
    m_jour = re.search(rf"(?:nous sommes|on est)(?: deja)? (?:le |un |ce )?({_JOUR})\b", plat)
    decalage = 0
    if not m_jour:
        for motif, ecart in _RELATIVES:
            m_jour = re.search(rf"(?:{motif.pattern})(?: (?:soir|matin))?\W{{1,3}}({_JOUR})\b(?! \d)", plat)
            if m_jour:
                decalage = ecart
                break
    if not m_jour:
        return None, False
    semaine = (JOURS.index(m_jour.group(1)) - decalage) % 7
    return repere - timedelta(days=(repere.weekday() - semaine) % 7), False


def dates_du_message(plat: str, jour: date | None, exact: bool, repere: date, passe: bool) -> list[DateLue]:
    """Les dates d'une phrase déjà aplatie. ``passe`` : un jour de la semaine
    seul (« samedi ») est le dernier écoulé, sinon le prochain à venir."""
    ici = jour or repere
    trouvees: list[DateLue] = []

    def ajouter(m: re.Match[str], valeur: date | None) -> None:
        if valeur and not any(t.debut < m.end() and m.start() < t.fin for t in trouvees):
            trouvees.append(DateLue(m.start(), m.end(), valeur))

    for m in _ABSOLUE.finditer(plat):
        # Sans le jour du message, une date complète n'est comparable à rien ; on réserve quand même sa place.
        ajouter(m, _lire_absolue(m, ici) if exact else date.min)
    if exact:
        for m in _QUANTIEME.finditer(plat):
            possibles = [d for n in (-1, 0, 1) if (p := _plus_mois(ici.replace(day=1), n))
                         and (d := _date(p.year, p.month, int(m["quantieme"])))]
            voulues = [d for d in possibles if (d <= ici if passe else d >= ici)]
            ajouter(m, min(voulues, key=lambda d: abs(d - ici), default=None))
    for m in _ECART.finditer(plat):
        n, unite = _nombre(m["n"]), m["u"]
        sens = -1 if m["mot"] in ("il y a", "voila", "depuis") else 1
        if unite.startswith("h"):
            ajouter(m, ici + timedelta(days=sens * ((n + 23) // 24)))
        elif unite.startswith(("j", "s")):
            ajouter(m, ici + timedelta(days=sens * n * (7 if unite.startswith("s") else 1)))
        else:
            ajouter(m, _plus_mois(ici, sens * n * (1 if unite == "mois" else 12)))
    for motif, ecart in _RELATIVES:
        for m in motif.finditer(plat):
            ajouter(m, ici + timedelta(days=ecart))
    if jour:
        for m in _SEMAINE.finditer(plat):
            cible = JOURS.index(m["jour"])
            if m["sens"] in ("dernier", "passe") or (passe and m["sens"] != "prochain"):
                ajouter(m, ici - timedelta(days=(ici.weekday() - cible) % 7 or (7 if m["sens"] else 0)))
            else:
                ajouter(m, ici + timedelta(days=(cible - ici.weekday()) % 7 or (7 if m["sens"] else 0)))
    return sorted((t for t in trouvees if t.jour != date.min), key=lambda t: t.debut)


# ------------------------------------------------------------------ délais
def echeance_legale(depart: date, regle: DelaiLegal) -> date:
    """Dernier jour du délai ; le jour du fait ne compte pas."""
    if regle.unite == "jours":
        fin = depart + timedelta(days=regle.nombre)
    elif regle.unite == "jours ouvrés":
        fin, restants = depart, regle.nombre
        while restants:
            fin += timedelta(days=1)
            restants -= est_ouvrable(fin)
    elif regle.unite == "ans":
        fin = _plus_mois(depart, 12 * regle.nombre)
    else:
        fin = _plus_mois(depart, regle.nombre)
        if regle.unite == "fin de mois":
            fin = fin.replace(day=calendar.monthrange(fin.year, fin.month)[1])
    while regle.report and not est_ouvrable(fin):
        fin += timedelta(days=1)
    return fin


def _phrases(plat: str) -> list[str]:
    return [p for p in re.split(r"(?<=[.!?;])\s+|\n+", plat) if p.strip()]


def _en_lettres(jour: date) -> str:
    noms = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
            "novembre", "décembre")
    return f"{JOURS[jour.weekday()]} {jour.day} {noms[jour.month - 1]} {jour.year}"


def _reste(jours: int) -> str:
    return {0: "aujourd'hui", 1: "demain"}.get(jours, f"dans {jours} jours")


def delai_proche(texte: str, reception: date | None = None, aujourd_hui: date | None = None) -> Delai | None:
    """L'échéance la plus proche du message, si elle tombe dans les deux
    jours. ``reception`` : le jour où la mairie a reçu le message ; à défaut,
    celui que le message indique. ``aujourd_hui`` ne sert qu'à deviner
    l'année d'une date écrite sans elle."""
    plat = _plat(texte)
    repere = reception or aujourd_hui or date.today()
    ecrit, exact = jour_du_message(texte, repere)
    if reception and not exact:
        ecrit, exact = reception, True
    ici = ecrit or repere
    trouves: list[Delai] = []

    def retenir(echeance: date, motif: str) -> None:
        restant = (echeance - ici).days
        if 0 <= restant <= JOURS_URGENCE:
            # La date n'est affichée que si le jour du message est connu pour de bon.
            quand = f"{_en_lettres(echeance)}, " if exact else ""
            trouves.append(Delai(echeance, restant, f"{motif} : {quand}{_reste(restant)}"))

    piece_manquante = bool(_PIECE.search(plat) and _MANQUE.search(plat))
    for phrase in _phrases(plat):
        for lue in dates_du_message(phrase, ecrit, exact, repere, passe=False):
            avant = phrase[: lue.debut]
            if _ICI.search(avant) and lue.jour == ici:
                continue  # la date du message, pas une échéance
            ferme = _FERMETURE.search(phrase) and _OBJET_FERMETURE.search(phrase)
            borne = (_BORNE.search(avant) or re.match(r"(?:sous|d'ici)\b", phrase[lue.debut :])) and _DEMARCHE.search(phrase)
            if (_ECHEANCE.search(phrase) or ferme or borne) and not _HORAIRES.search(phrase):
                retenir(lue.jour, "échéance écrite dans le message")
            elif piece_manquante and _EVENEMENT.search(phrase):
                retenir(lue.jour, "départ ou cérémonie proche, document manquant")
        passees = [d for d in dates_du_message(phrase, ecrit, exact, repere, passe=True) if d.jour <= ici]
        for regle in DELAIS_LEGAUX:
            if (regle.contexte and not re.search(regle.contexte, plat, re.DOTALL)) or (
                regle.sauf and re.search(regle.sauf, plat)
            ):
                continue
            for fait in re.finditer(regle.fait, phrase):
                # La date la plus proche du fait, dans la même phrase.
                proche = min(passees, key=lambda d: min(abs(d.debut - fait.end()), abs(fait.start() - d.fin)), default=None)
                if proche:
                    retenir(echeance_legale(proche.jour, regle), f"délai légal, {regle.nom}")
    return min(trouves, key=lambda d: d.restant, default=None)


class TrieurAvecDelais:
    """Complète une méthode de tri : une demande dont le délai expire dans
    les deux jours est urgente, même si la méthode ne l'a pas vu.
    ``reception`` : jour de réception des demandes qui n'en ont pas."""

    def __init__(self, trieur: Trieur, reception: date | None = None) -> None:
        self.trieur = trieur
        self.reception = reception
        self.nom = f"{trieur.nom} + délais"

    def trier(self, demandes: list[Demande]) -> list[Tri]:
        tris = self.trieur.trier(demandes)
        for demande, tri in zip(demandes, tris):
            delai = delai_proche(demande.texte, demande.reception or self.reception)
            if delai:
                tri.detail = "; ".join(filter(None, [tri.detail, delai.motif]))
                tri.urgent = True
        return tris
