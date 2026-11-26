"""Mesure et comparaison des méthodes sur des demandes annotées.

Indicateurs :

* **service juste** : part des demandes envoyées au bon service ; détail
  par service (rappel : demandes du service bien orientées ; précision :
  demandes orientées vers ce service qui lui revenaient) ;
* **urgences repérées** : part des demandes urgentes signalées comme telles.
  C'est l'indicateur qui compte le plus : une urgence manquée attend son tour
  dans la file ordinaire ;
* **fausses alertes** : demandes ordinaires signalées urgentes. Elles coûtent
  du temps aux agents, pas de risque pour les usagers.
"""

from __future__ import annotations

import time
from collections import Counter
from dataclasses import dataclass, field

from .demandes import Demande, Tri, Trieur
from .services import CODES, PAR_CODE


@dataclass
class RapportMethode:
    nom: str
    total: int = 0
    services_justes: int = 0
    #: Par service : (demandes attendues, bien orientées, orientées vers lui).
    par_service: dict[str, list[int]] = field(default_factory=lambda: {c: [0, 0, 0] for c in CODES})
    confusions: Counter[tuple[str, str]] = field(default_factory=Counter)
    urgences: int = 0
    urgences_reperees: int = 0
    ordinaires: int = 0
    fausses_alertes: int = 0
    urgences_manquees: list[tuple[Demande, Tri]] = field(default_factory=list)
    alertes_en_trop: list[tuple[Demande, Tri]] = field(default_factory=list)
    erreurs_service: list[tuple[Demande, Tri]] = field(default_factory=list)
    justifications_retirees: int = 0
    duree_s: float = 0.0


def evaluer(demandes: list[Demande], trieur: Trieur) -> RapportMethode:
    annotees = [d for d in demandes if d.service and d.urgent is not None]
    if len(annotees) != len(demandes):
        raise ValueError("toutes les demandes doivent être annotées (service et urgence)")
    depart = time.perf_counter()
    tris = trieur.trier(annotees)
    rapport = RapportMethode(trieur.nom, total=len(annotees), duree_s=time.perf_counter() - depart)
    for demande, tri in zip(annotees, tris):
        rapport.par_service[demande.service][0] += 1
        rapport.par_service[tri.service][2] += 1
        if tri.service == demande.service:
            rapport.services_justes += 1
            rapport.par_service[demande.service][1] += 1
        else:
            rapport.confusions[(demande.service, tri.service)] += 1
            rapport.erreurs_service.append((demande, tri))
        if demande.urgent:
            rapport.urgences += 1
            if tri.urgent:
                rapport.urgences_reperees += 1
            else:
                rapport.urgences_manquees.append((demande, tri))
        else:
            rapport.ordinaires += 1
            if tri.urgent:
                rapport.fausses_alertes += 1
                rapport.alertes_en_trop.append((demande, tri))
        if tri.detail.startswith("justification absente"):
            rapport.justifications_retirees += 1
    return rapport


def _part(n: int, total: int) -> str:
    return f"{n}/{total} ({n / total:.0%})".replace(".", ",") if total else "–"


def tableau_comparatif(rapports: list[RapportMethode]) -> str:
    lignes = [
        "| Méthode | Service juste | Urgences repérées | Fausses alertes | Durée |",
        "|---|---|---|---|---|",
    ]
    for r in rapports:
        lignes.append(
            f"| {r.nom} | {_part(r.services_justes, r.total)} | {_part(r.urgences_reperees, r.urgences)} "
            f"| {_part(r.fausses_alertes, r.ordinaires)} | {r.duree_s:.0f} s |"
        )
    return "\n".join(lignes)


def tableau_par_service(rapports: list[RapportMethode]) -> str:
    """Rappel de chaque service, méthode par méthode."""
    lignes = [
        "| Service | Demandes | " + " | ".join(r.nom for r in rapports) + " |",
        "|---|---:|" + "---:|" * len(rapports),
    ]
    for code in CODES:
        attendues = rapports[0].par_service[code][0] if rapports else 0
        cellules = [f"{r.par_service[code][1]}/{attendues}" for r in rapports]
        lignes.append(f"| {PAR_CODE[code].libelle} | {attendues} | " + " | ".join(cellules) + " |")
    return "\n".join(lignes)


def details(rapport: RapportMethode) -> str:
    lignes = [f"### {rapport.nom}", ""]
    if rapport.urgences_manquees:
        lignes.append("Urgences manquées :")
        lignes += [f"- {d.id} ({d.service}) : {d.texte}" for d, _ in rapport.urgences_manquees]
        lignes.append("")
    if rapport.alertes_en_trop:
        lignes.append("Fausses alertes :")
        lignes += [f"- {d.id} : {d.texte}" for d, _ in rapport.alertes_en_trop]
        lignes.append("")
    if rapport.erreurs_service:
        lignes.append("Erreurs de service (attendu → proposé) :")
        lignes += [
            f"- {d.id} {d.service} → {t.service} : {d.texte}" + (f" [{t.detail}]" if t.detail else "")
            for d, t in rapport.erreurs_service
        ]
        lignes.append("")
    if rapport.justifications_retirees:
        lignes.append(f"Justifications retirées (absentes du message) : {rapport.justifications_retirees}")
    return "\n".join(lignes)
