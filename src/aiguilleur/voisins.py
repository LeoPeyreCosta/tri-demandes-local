"""Méthode 2 : plus proches voisins par embeddings.

Chaque demande est transformée en vecteur par un modèle d'embeddings local,
``bge-m3`` via Ollama, qui est multilingue. (``nomic-embed-text``, entraîné
surtout sur de l'anglais, ne sépare pas les demandes françaises : 33 % de
services justes sur le corpus de développement, contre 56 % pour bge-m3.)

Une nouvelle demande prend le service des demandes déjà triées qui lui
ressemblent le plus (vote des k plus proches, pondéré par la ressemblance).
Cette méthode a besoin d'un historique de demandes déjà triées à la main :
c'est son principal coût.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Protocol

import requests

from .demandes import Demande, Tri


class ClientEmbeddings(Protocol):
    def vecteurs(self, textes: list[str]) -> list[list[float]]: ...


@dataclass
class EmbeddingsOllama:
    modele: str = "bge-m3"
    url: str = "http://127.0.0.1:11434"  # pas localhost : voir llm.py
    #: Préfixe ajouté à chaque texte (nomic-embed-text attend « classification: » ;
    #: bge-m3 n'en demande pas).
    prefixe: str = ""
    delai: float = 300.0

    def vecteurs(self, textes: list[str]) -> list[list[float]]:
        reponse = requests.post(
            f"{self.url}/api/embed",
            json={"model": self.modele, "input": [self.prefixe + t for t in textes]},
            timeout=self.delai,
        )
        reponse.raise_for_status()
        return reponse.json()["embeddings"]


def cosinus(a: list[float], b: list[float]) -> float:
    produit = sum(x * y for x, y in zip(a, b))
    normes = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return produit / normes if normes else 0.0


def plus_proches(
    demandes: list[Demande], references: list[Demande], client: ClientEmbeddings, k: int
) -> list[list[tuple[float, Demande]]]:
    """Pour chaque demande, les ``k`` références les plus ressemblantes
    (similarité cosinus), en excluant la demande elle-même si elle en fait
    partie (même identifiant)."""
    vecteurs_ref = client.vecteurs([e.texte for e in references])
    vecteurs = client.vecteurs([d.texte for d in demandes])
    return [
        sorted(
            ((cosinus(vecteur, v), e) for e, v in zip(references, vecteurs_ref) if e.id != demande.id),
            key=lambda paire: -paire[0],
        )[:k]
        for demande, vecteur in zip(demandes, vecteurs)
    ]


@dataclass
class TrieurVoisins:
    """``exemples`` : demandes annotées qui servent de référence. Une demande
    qui figure elle-même parmi les exemples (même identifiant) en est exclue
    au moment de son tri : on ne se compare pas à soi-même."""

    exemples: list[Demande]
    client: ClientEmbeddings = field(default_factory=EmbeddingsOllama)
    k: int = 5
    #: Part (pondérée) de voisins urgents à partir de laquelle la demande est
    #: déclarée urgente. Sous 0,5 : on préfère une fausse alerte à un oubli.
    seuil_urgence: float = 0.4
    nom: str = "plus proches voisins"

    def trier(self, demandes: list[Demande]) -> list[Tri]:
        references = [e for e in self.exemples if e.service]
        if not references:
            raise ValueError("aucun exemple annoté : cette méthode a besoin de demandes déjà triées")
        tris = []
        for proches in plus_proches(demandes, references, self.client, self.k):
            votes: dict[str, float] = defaultdict(float)
            for similarite, exemple in proches:
                votes[exemple.service or ""] += similarite  # les références sont annotées
            service = max(votes, key=lambda code: votes[code])
            poids = sum(s for s, _ in proches)
            urgence = sum(s for s, e in proches if e.urgent) / poids if poids else 0.0
            detail = ", ".join(f"{e.id} ({e.service}{', urgent' if e.urgent else ''}, {s:.2f})" for s, e in proches)
            tris.append(Tri(service, urgence >= self.seuil_urgence, detail=detail))
        return tris
