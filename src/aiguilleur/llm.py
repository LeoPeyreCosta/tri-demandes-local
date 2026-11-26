"""Méthode 3 : un modèle de langue local (Ollama), sans exemple annoté.

Le modèle reçoit la liste des services, leur périmètre et la définition de
l'urgence, puis répond par un objet JSON imposé par un schéma : le service,
l'urgence, et le passage du message qui justifie ce choix. Le code vérifie
que ce passage figure bien dans le message ; sinon, la justification est
retirée et signalée (le tri, lui, est conservé : une urgence non justifiée
reste traitée comme une urgence).
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Protocol

import requests

from .demandes import Demande, Tri, normaliser
from .mots_cles import TrieurMotsCles
from .voisins import ClientEmbeddings, plus_proches
from .services import CODES, DEFINITION_URGENCE, SERVICES

journal = logging.getLogger(__name__)

SCHEMA: dict = {
    "type": "object",
    "properties": {
        "service": {"type": "string", "enum": list(CODES)},
        "urgent": {"type": "boolean"},
        "extrait": {"type": "string"},
    },
    "required": ["service", "urgent", "extrait"],
}

_LISTE = "\n".join(f"- {s.code} ({s.libelle}) : {s.perimetre}" for s in SERVICES)
CONSIGNE = f"""Tu orientes les messages que les habitants envoient à leur mairie vers le service qui doit les traiter.
Services :
{_LISTE}
Choisis le service qui doit agir en premier. Le lieu cité (une école, une salle) ne suffit pas : c'est la nature du problème qui compte. Si la mairie n'est pas compétente, choisis AUTRE.
Urgence : {DEFINITION_URGENCE} En cas de doute sur l'urgence, réponds urgent.
« extrait » : la phrase du message, recopiée telle quelle, qui montre de quoi il s'agit. N'écris pas d'explication."""


class ClientLLM(Protocol):
    def classer(self, message: str, exemples: str = "") -> dict: ...


@dataclass
class ClientOllama:
    modele: str = "mistral"
    #: 127.0.0.1 plutôt que localhost : sous Windows, localhost essaie d'abord
    #: l'IPv6 (::1), où Ollama n'écoute pas, et chaque requête perd environ
    #: 2 secondes avant de se rabattre sur l'IPv4.
    url: str = "http://127.0.0.1:11434"
    delai: float = 300.0
    #: Réponses déjà obtenues : la méthode combinée réutilise celles du modèle seul.
    _cache: dict[tuple[str, str], dict] = field(default_factory=dict, init=False, repr=False)

    def disponible(self) -> bool:
        try:
            requests.get(f"{self.url}/api/tags", timeout=3).raise_for_status()
            return True
        except requests.RequestException:
            return False

    def classer(self, message: str, exemples: str = "") -> dict:
        """``exemples`` : demandes déjà triées, montrées au modèle avant le message."""
        if (message, exemples) not in self._cache:
            self._cache[(message, exemples)] = self._demander(message, exemples)
        return dict(self._cache[(message, exemples)])

    def _demander(self, message: str, exemples: str) -> dict:
        contenu = message
        if exemples:
            contenu = (
                "Demandes déjà triées par les agents, les plus ressemblantes à ce message :\n"
                f"{exemples}\n\nMessage à orienter :\n{message}"
            )
        reponse = requests.post(
            f"{self.url}/api/chat",
            json={
                "model": self.modele,
                "messages": [
                    {"role": "system", "content": CONSIGNE},
                    {"role": "user", "content": contenu},
                ],
                "format": SCHEMA,
                "stream": False,
                # Plafond de longueur : sous sortie imposée, le modèle peut boucler sans fin ;
                # une réponse coupée est illisible, donc renvoyée au tri manuel.
                "options": {"temperature": 0, "num_predict": 300},
            },
            timeout=self.delai,
        )
        reponse.raise_for_status()
        return analyser_reponse(reponse.json()["message"]["content"])


def analyser_reponse(contenu: str) -> dict:
    """Réponse du modèle, ramenée à {service, urgent, justification}. Un
    service inconnu devient « AUTRE » ; une réponse illisible aussi, mais
    marquée urgente : on ne laisse pas passer en silence un message qu'on
    n'a pas su lire."""
    try:
        donnees = json.loads(contenu)
    except json.JSONDecodeError:
        bloc = re.search(r"\{.*\}", contenu, re.DOTALL)
        try:
            donnees = json.loads(bloc.group()) if bloc else None
        except json.JSONDecodeError:
            donnees = None
    if not isinstance(donnees, dict):
        journal.warning("Réponse du modèle illisible : %.80s", contenu)
        return {"service": "AUTRE", "urgent": True, "justification": "", "illisible": True}
    service = donnees.get("service")
    justification = donnees.get("extrait")
    return {
        "service": service if service in CODES else "AUTRE",
        "urgent": donnees.get("urgent") is True,
        "justification": justification.strip() if isinstance(justification, str) else "",
    }


def justification_presente(justification: str, message: str, seuil: float = 0.8) -> bool:
    """Vrai si la justification se retrouve dans le message, à quelques mots
    près (le modèle recopie rarement à la lettre)."""
    cible = normaliser(justification).split()
    mots = normaliser(message).split()
    if not cible:
        return False
    n = len(cible)
    comparateur = SequenceMatcher(None, autojunk=False)
    comparateur.set_seq2(cible)
    for debut in range(max(1, len(mots) - n + 3)):
        for taille in (n - 1, n, n + 1):
            comparateur.set_seq1(mots[debut : debut + taille])
            if comparateur.quick_ratio() >= seuil and comparateur.ratio() >= seuil:
                return True
    return False


def _trier_une(client: ClientLLM, demande: Demande, exemples: str = "") -> Tri:
    reponse = client.classer(demande.texte, exemples) if exemples else client.classer(demande.texte)
    justification, detail = reponse["justification"], ""
    if reponse.get("illisible"):
        detail = "réponse du modèle illisible : à trier à la main"
    elif justification and not justification_presente(justification, demande.texte):
        # Y compris un extrait recopié d'un exemple : il doit venir du message.
        detail = f"justification absente du message, retirée : « {justification} »"
        justification = ""
    return Tri(reponse["service"], reponse["urgent"], justification, detail)


@dataclass
class TrieurLLM:
    client: ClientLLM
    nom: str = "modèle de langue"

    def trier(self, demandes: list[Demande]) -> list[Tri]:
        return [_trier_une(self.client, demande) for demande in demandes]


@dataclass
class TrieurLLMExemples:
    """Le modèle de langue, à qui l'on montre pour chaque demande les ``k``
    demandes déjà triées les plus ressemblantes (trouvées par embeddings),
    avec leur service et leur urgence. Combine les deux autres méthodes ;
    comme les voisins, elle a besoin d'un historique trié à la main."""

    client: ClientLLM
    exemples: list[Demande]
    embeddings: ClientEmbeddings
    k: int = 5
    nom: str = "modèle + exemples"

    def trier(self, demandes: list[Demande]) -> list[Tri]:
        references = [e for e in self.exemples if e.service]
        if not references:
            raise ValueError("aucun exemple annoté : cette méthode a besoin de demandes déjà triées")
        tris = []
        for demande, proches in zip(demandes, plus_proches(demandes, references, self.embeddings, self.k)):
            exemples = "\n".join(
                f"- « {e.texte} » → {e.service}{' (urgent)' if e.urgent else ''}" for _, e in proches
            )
            tri = _trier_une(self.client, demande, exemples)
            tri.detail = "; ".join(filter(None, [tri.detail, "exemples : " + ", ".join(e.id for _, e in proches)]))
            tris.append(tri)
        return tris


@dataclass
class TrieurCombine:
    """Service choisi par le modèle de langue ; urgence si le modèle OU les
    mots-clés la signalent. On accepte plus de fausses alertes pour en
    manquer moins."""

    client: ClientLLM
    nom: str = "modèle + mots d'urgence"

    def trier(self, demandes: list[Demande]) -> list[Tri]:
        tris = TrieurLLM(self.client).trier(demandes)
        alertes = TrieurMotsCles().trier(demandes)
        for tri, alerte in zip(tris, alertes):
            if alerte.urgent and not tri.urgent:
                tri.urgent = True
                tri.detail = (tri.detail + " ; " if tri.detail else "") + "urgence ajoutée par les mots-clés"
        return tris
