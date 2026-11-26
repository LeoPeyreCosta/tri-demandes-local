"""Méthode 1 : mots-clés. Aucune donnée d'apprentissage, aucun modèle.

Chaque service a sa liste de mots (voir :mod:`aiguilleur.services`) ; la
demande va au service dont elle contient le plus de mots, à « Autre » si elle
n'en contient aucun. Elle est urgente si elle contient un mot d'urgence.
C'est la méthode qu'on écrirait en une après-midi : elle sert de point de
comparaison.
"""

from __future__ import annotations

from .demandes import Demande, Tri, normaliser, trouve
from .services import MOTS_URGENCE, SERVICES


class TrieurMotsCles:
    nom = "mots-clés"

    def trier_une(self, texte: str) -> Tri:
        normalise = normaliser(texte)
        trouves = {s.code: [m for m in s.mots_cles if trouve(normalise, m)] for s in SERVICES}
        meilleur = max(SERVICES, key=lambda s: len(trouves[s.code]))  # à égalité : ordre de la liste
        service = meilleur.code if trouves[meilleur.code] else "AUTRE"
        alertes = [m for m in MOTS_URGENCE if trouve(normalise, m)]
        detail = ", ".join(m.rstrip("*") for m in trouves[service]) or "aucun mot-clé"
        if alertes:
            detail += f" ; urgence : {', '.join(m.rstrip('*') for m in alertes)}"
        return Tri(service, bool(alertes), detail=detail)

    def trier(self, demandes: list[Demande]) -> list[Tri]:
        return [self.trier_une(d.texte) for d in demandes]
