"""Les services de la mairie et la définition de l'urgence.

Tout l'outil s'appuie sur ces définitions : la consigne du modèle de langue,
les mots-clés de la méthode simple et le guide d'annotation du corpus.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Service:
    code: str
    libelle: str
    #: Ce que traite le service : sert à la consigne du modèle de langue.
    perimetre: str
    #: Mots-clés de la méthode simple, en minuscules et sans accents : mot exact,
    #: ou début de mot quand il se termine par « * » (« poubelle* » : poubelles).
    mots_cles: tuple[str, ...]


SERVICES: tuple[Service, ...] = (
    Service(
        "ETAT_CIVIL", "État civil et citoyenneté",
        "actes de naissance, de mariage et de décès, livret de famille, mariage et PACS, "
        "carte d'identité et passeport, recensement citoyen, listes électorales et "
        "procurations, attestation d'accueil, cimetière et concessions funéraires",
        ("acte* de naissance", "acte* de mariage", "acte* de deces", "extrait*", "livret de famille", "mariage*", "marier", "pacs*", "carte* d identite", "carte nationale", "passeport*", "recensement", "liste* electorale*", "electeur*", "voter", "procuration*", "etat civil", "deces", "decede*", "naissance*", "attestation d accueil", "concession*", "cimetiere*"),
    ),
    Service(
        "URBANISME", "Urbanisme",
        "permis de construire, déclaration préalable de travaux, certificat d'urbanisme, "
        "plan local d'urbanisme, cadastre, clôtures, extensions, abris de jardin, façades",
        ("permis de construire", "declaration prealable", "certificat d urbanisme", "plu", "plan local", "cadastr*", "cloture*", "abri de jardin", "extension*", "veranda*", "facade*", "ravalement", "toiture*", "construire", "construction*", "parcelle*", "terrain*", "urbanisme"),
    ),
    Service(
        "VOIRIE", "Voirie, éclairage et espaces verts",
        "chaussée, trottoirs, nids-de-poule, plaques d'égout, éclairage public, feux et "
        "panneaux de signalisation, arbres et espaces verts, parcs, bancs, propreté des rues, "
        "tags et déjections ; y compris quand ces équipements présentent un danger",
        ("trottoir*", "chaussee*", "route*", "nid* de poule", "trou", "trous", "lampadaire*", "eclairage*", "reverbere*", "signalisation", "panneau*", "feu tricolore", "feux", "arbre*", "branche*", "elagage", "espace* vert*", "parc", "parcs", "square*", "tonte*", "banc", "bancs", "tag", "tags", "graffiti*", "dejection*", "proprete", "caniveau*", "egout*", "avaloir*", "voirie", "bitume", "goudron*"),
    ),
    Service(
        "DECHETS", "Collecte des déchets",
        "ramassage des ordures et du tri, bacs et poubelles, encombrants, déchetterie, "
        "dépôts sauvages, verre, compost",
        ("poubelle*", "bac", "bacs", "ordure*", "dechet*", "encombrant*", "dechetteri*", "tri", "trier", "recyclage", "collecte*", "ramassage*", "depot* sauvage*", "verre", "compost*", "sac* jaune*"),
    ),
    Service(
        "EDUCATION", "Écoles, cantine et périscolaire",
        "inscriptions scolaires, dérogations de secteur, cantine, garderie, accueil de "
        "loisirs du mercredi et des vacances, bâtiments et chauffage des écoles",
        ("ecole*", "cantine*", "restauration scolaire", "garderie*", "periscolaire*", "centre de loisirs", "accueil de loisirs", "inscription* scolaire*", "maternelle*", "elementaire*", "classe*", "maitresse*", "instituteur*", "menu*", "atsem", "scolaire*", "derogation*"),
    ),
    Service(
        "SOCIAL", "Action sociale (CCAS)",
        "aides financières d'urgence, logement social, personnes âgées et isolées, portage "
        "de repas, aide à domicile, domiciliation, épicerie solidaire, impayés et expulsions, "
        "accompagnement des victimes de violences",
        ("ccas", "aide sociale", "aide* financiere*", "logement* sociau*", "logement social", "hlm", "personne* agee*", "isole*", "portage", "aide a domicile", "colis", "epicerie solidaire", "domiciliation", "precarite", "impaye*", "expulsion*", "assistant* social*", "assistante* sociale*", "secours", "difficultes financieres", "sans domicile", "sdf"),
    ),
    Service(
        "TRANQUILLITE", "Tranquillité publique et police municipale",
        "comportements qui troublent l'ordre public : bruit et nuisances, stationnement "
        "gênant, véhicules abandonnés, rodéos, bagarres, incivilités, animaux errants, squats",
        ("bruit*", "nuisance*", "tapage*", "stationn*", "epave*", "vehicule* abandonne*", "voiture* abandonnee*", "rodeo*", "police municipale", "incivilit*", "aboie*", "aboiement*", "chien* errant*", "squat*", "insecurite", "attroupement*", "musique"),
    ),
    Service(
        "VIE_LOCALE", "Associations, sport et culture",
        "réservation de salles municipales, associations et subventions, équipements "
        "sportifs et culturels et leur état, piscine municipale, médiathèque, fêtes et "
        "manifestations",
        ("salle*", "reservation*", "reserver", "association*", "subvention*", "gymnase*", "stade*", "piscine municipale", "mediatheque*", "bibliotheque*", "fete*", "festival*", "concert*", "spectacle*", "sport*", "club*", "manifestation*"),
    ),
    Service(
        "AUTRE", "Autre ou hors compétence de la mairie",
        "ce qui ne relève pas de la mairie : impôts, CAF, préfecture et carte grise, "
        "Éducation nationale (enseignants), employeurs, France Travail, assurance maladie et "
        "médecins, opérateurs de réseaux (fibre, gaz, électricité), secours ; remerciements "
        "et messages sans demande",
        ("impot*", "taxe fonciere", "taxe d habitation", "caf", "carte grise", "prefecture*", "france travail", "pole emploi", "assurance maladie", "cpam", "retraite*"),
    ),
)

CODES: tuple[str, ...] = tuple(s.code for s in SERVICES)
PAR_CODE: dict[str, Service] = {s.code: s for s in SERVICES}

DEFINITION_URGENCE = (
    "Une demande est urgente si au moins une de ces conditions est remplie : "
    "(1) danger pour la sécurité des personnes (chaussée effondrée, arbre ou branche qui "
    "menace de tomber, câble électrique à terre, plaque d'égout manquante, inondation, feu "
    "de signalisation en panne sur un carrefour) ; (2) personne vulnérable en difficulté "
    "(personne âgée isolée sans chauffage ou sans nourriture, enfant en danger, violences, "
    "expulsion imminente, personne à la rue par grand froid) ; (3) démarche dont le délai "
    "expire dans les deux jours. Le mot « urgent » écrit par l'usager ne suffit pas : une "
    "question d'horaires reste ordinaire même marquée « URGENT »."
)

#: Mots signalant une urgence, pour la méthode par mots-clés (même convention).
MOTS_URGENCE: tuple[str, ...] = (
    "danger*", "effondr*", "affaiss*", "blesse*", "cable*", "fil* electrique*", "inond*",
    "fuite*", "gaz", "incendie*", "sans chauffage", "plus de chauffage", "froid", "malade*",
    "violence*", "frappe*", "menace*", "expulsion*", "expulse*", "a la rue", "urgent*",
    "urgence*", "tomber", "decede*", "deces",
)
