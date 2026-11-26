"""Faux modèles pour les tests : ni GPU, ni réseau."""

from __future__ import annotations

import pytest

from aiguilleur.demandes import normaliser


class EmbeddingsFactices:
    """Un vecteur par mot du vocabulaire : deux textes se ressemblent s'ils
    partagent des mots. Assez pour tester le vote des voisins."""

    def __init__(self):
        self.vocabulaire: dict[str, int] = {}
        self.appels = 0

    def vecteurs(self, textes: list[str]) -> list[list[float]]:
        self.appels += 1
        mots = [normaliser(t).split() for t in textes]
        for liste in mots:
            for mot in liste:
                self.vocabulaire.setdefault(mot, len(self.vocabulaire))
        return [[float(m in liste) for m in self.vocabulaire] for liste in mots]


class ClientFactice:
    """Répond selon une table message → réponse, ou une réponse par défaut."""

    def __init__(self, reponses: dict[str, dict] | None = None, defaut: dict | None = None):
        self.reponses = reponses or {}
        self.defaut = defaut or {"service": "AUTRE", "urgent": False, "justification": ""}
        self.messages: list[str] = []
        self.exemples: list[str] = []

    def classer(self, message: str, exemples: str = "") -> dict:
        self.messages.append(message)
        self.exemples.append(exemples)
        return dict(self.reponses.get(message, self.defaut))


@pytest.fixture
def embeddings_factices():
    return EmbeddingsFactices()


@pytest.fixture
def client_factice():
    return ClientFactice
