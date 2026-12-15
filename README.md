# Tri des demandes d'usagers, en local

[![Tests](https://github.com/LeoPeyreCosta/tri-demandes-local/actions/workflows/tests.yml/badge.svg)](https://github.com/LeoPeyreCosta/tri-demandes-local/actions/workflows/tests.yml)

Orienter les messages que les habitants envoient à leur mairie vers le bon
service (état civil, voirie, action sociale…) et repérer ceux qui sont
urgents, **sans envoyer les messages hors de la machine**. Plusieurs
méthodes sont comparées sur les mêmes demandes : des mots-clés, les plus
proches voisins dans un espace d'embeddings (bge-m3), un modèle de langue
(mistral) servi par [Ollama](https://ollama.com), et ce même modèle à qui
l'on montre les demandes déjà triées les plus ressemblantes, la méthode qui
donne les meilleurs résultats.

**En bref**

- **Mesuré** sur 181 demandes fictives annotées (service et urgence), dont
  90 de contrôle versées avant d'être mesurées. La meilleure méthode, le
  modèle (mistral 7B) à qui l'on montre les 5 demandes déjà triées les plus
  proches, envoie 79 à 81 % des demandes au bon service selon le corpus,
  repère 42 urgences sur 47 et signale à tort 25 demandes ordinaires sur
  134 ; elle a été ajoutée après les contrôles, mais sans réglage. Depuis
  décembre, le code calcule en plus les délais légaux (une déclaration de
  naissance à faire avant demain), sans fausse alerte ajoutée. Les
  mots-clés ne repèrent que 15 urgences sur 47. Environ 0,7 seconde par
  demande sur une RTX 3080.
- **Lancer** : `pip install -e .`, `ollama pull mistral`, `ollama pull
  bge-m3`, puis `aiguilleur trier corpus/controle/demandes.jsonl --exemples
  corpus/developpement/demandes.jsonl` ; le résultat (`.tri.csv`) s'ouvre
  dans un tableur ([Installation](#installation)).
- **Limites** : corpus petits, écrits et annotés par une seule personne ;
  les demandes qui ne relèvent pas de la mairie restent mal reconnues.
  L'outil propose, un agent valide ; ce n'est pas un service d'urgence
  ([Limites](#limites)).

## Le problème

Une mairie reçoit chaque jour des messages par formulaire, courriel ou
accueil : un lampadaire éteint, une demande d'acte de naissance, un voisin
bruyant, une personne âgée qu'on n'a pas vue depuis trois jours. Quelqu'un
doit les lire un par un pour les transmettre au bon service, et le message
urgent attend son tour dans la pile. Ces messages contiennent des données
personnelles, parfois sensibles (santé, violences, difficultés financières) :
les confier à un service d'IA en ligne pose problème.

Deux questions guident le projet : un modèle de langue local trie-t-il mieux
qu'une méthode simple ? Et repère-t-il les urgences, l'erreur qui compte le
plus ?

## Exemple (sortie réelle)

Quatre demandes du corpus de contrôle, triées par
`aiguilleur trier exemple.csv` (modèle de langue) :

| Demande | Service proposé | Urgent | Extrait vérifié | Verdict |
|---|---|---|---|---|
| Un arbre est tombé en travers de la route de Montferrier après la tempête, les voitures font demi-tour dans le virage. | Voirie | oui | « …en travers de la route de Montferrier après la tempête… » | juste |
| URGENT : je voudrais connaître le programme du cinéma de plein air cet été. | Vie locale | oui | « je voudrais connaître le programme du cinéma de plein air cet été » | fausse alerte : le mot « URGENT » a suffi |
| Une dame âgée de mon immeuble a ses volets fermés depuis cinq jours, sa boîte aux lettres déborde et personne ne répond quand on frappe. | Tranquillité publique | oui | la phrase entière | urgence repérée, mais le service attendu est l'action sociale |
| Le professeur de mathématiques du collège donne beaucoup trop de devoirs, à qui m'adresser ? | Écoles | non | « Le professeur de mathématiques du collège donne beaucoup trop de devoirs » | relève de l'Éducation nationale, pas de la mairie |

Le fichier produit (`exemple.tri.csv`) s'ouvre dans un tableur, une ligne
par demande, avec l'extrait qui permet de vérifier le tri d'un coup d'œil.

## Les méthodes

| Méthode | Principe | Besoin |
|---|---|---|
| Mots-clés ([`mots_cles.py`](src/aiguilleur/mots_cles.py)) | le service dont le message contient le plus de mots ; urgent si un mot d'urgence apparaît | rien : une liste de mots par service |
| Plus proches voisins ([`voisins.py`](src/aiguilleur/voisins.py)) | le message devient un vecteur (bge-m3) ; vote des 5 demandes déjà triées les plus proches | un historique de demandes triées à la main |
| Modèle de langue ([`llm.py`](src/aiguilleur/llm.py)) | mistral lit la liste des services et la définition de l'urgence, et répond en JSON imposé par un schéma | une carte graphique (ou de la patience) |
| Modèle + exemples ([`llm.py`](src/aiguilleur/llm.py)) | le même, avec en plus les 5 demandes déjà triées les plus proches du message (trouvées par bge-m3), leur service et leur urgence | l'historique et la carte graphique |

Le service, son périmètre et la définition de l'urgence sont écrits une seule
fois, dans [`services.py`](src/aiguilleur/services.py), et partagés par les
méthodes et par le guide d'annotation.

### Les délais, calculés par le code

« Notre fils est né samedi, pouvez-vous me dire comment le déclarer ? »,
écrit un mercredi, est urgent : la déclaration se fait dans les cinq jours.
Rien dans le message ne le dit, et un petit modèle de langue compte mal les
jours. Un module sans modèle ([`delais.py`](src/aiguilleur/delais.py))
complète donc chaque méthode :

1. il cherche le jour où le message est écrit (« ce jeudi 10 décembre »,
   « demain vendredi »), ou prend la date de réception si elle est donnée ;
2. il relève les échéances écrites (« les inscriptions ferment demain à
   midi », « mon passeport est périmé et mon vol part vendredi ») ;
3. il applique dix délais légaux aux faits datés du message (naissance,
   affichage d'un permis, concession échue, animal en fourrière…), chacun
   avec la fiche de service-public.fr dont il vient, jours fériés compris.

Une démarche dont le délai expire dans les deux jours devient urgente, avec
le motif écrit (« délai légal, déclaration de naissance : jeudi 17 décembre
2026, demain »). Le calcul peut ajouter une urgence, jamais en retirer une.
`--sans-delais` l'enlève : les mesures du 26 novembre, plus bas, ont été
faites sans lui.

Garde-fous du modèle de langue :

- **Un extrait vérifié.** Le modèle recopie la phrase du message qui
  justifie son choix ; le code vérifie qu'elle s'y trouve. Sinon,
  l'extrait est retiré et signalé.
- **En cas de doute, urgent.** La consigne le demande, et une réponse
  illisible est renvoyée au tri manuel en étant marquée urgente : on préfère
  une fausse alerte à une urgence qui dort.
- **Longueur plafonnée.** Sous sortie imposée, une génération est partie en
  boucle pendant plus de cinq minutes ; la réponse est maintenant limitée à
  300 jetons, et une réponse coupée suit le chemin d'une réponse illisible.

## Évaluation

Mesures faites sur une seule carte graphique grand public (RTX 3080,
10 Go), avec des modèles qui tiennent dans sa mémoire : voir
[Matériel](#matériel).

Demandes fictives annotées à la main, service et urgence (voir
[`corpus/README.md`](corpus/README.md)) :

- **service juste** : part des demandes envoyées au bon service ;
- **urgences repérées** : part des demandes urgentes signalées comme
  telles. C'est l'indicateur prioritaire : une urgence manquée attend son
  tour dans la file ordinaire ;
- **fausses alertes** : demandes ordinaires signalées urgentes. Elles
  coûtent du temps aux agents, pas de risque pour les usagers.

Deux corpus : `developpement/` (91 demandes, dont 21 urgentes) a servi à la
mise au point ; `controle/` (54 demandes, dont 15 urgentes) a été écrit et
versé après le gel du code (commit `5abdd88`), puis mesuré une fois, sans
correction ensuite. La méthode des voisins prend ses exemples dans le
corpus de développement ; sur ce même corpus, chaque demande est comparée
aux 90 autres, jamais à elle-même.

### Contrôle (54 demandes, code gelé)

| Méthode | Service juste | Urgences repérées | Fausses alertes | Durée |
|---|---|---|---|---|
| Mots-clés | 33/54 (61 %) | 6/15 | 2/39 | < 1 s |
| Plus proches voisins (bge-m3, 91 exemples) | 40/54 (74 %) | 13/15 | 5/39 | 7 s |
| Modèle de langue (mistral) | 42/54 (78 %) | 12/15 | 13/39 | 29 s |
| Modèle + mots d'urgence | 42/54 (78 %) | 13/15 | 13/39 | 29 s |

### Développement (91 demandes)

| Méthode | Service juste | Urgences repérées | Fausses alertes |
|---|---|---|---|
| Mots-clés | 68/91 (75 %) | 6/21 | 2/70 |
| Plus proches voisins (bge-m3) | 51/91 (56 %) | 14/21 | 9/70 |
| Modèle de langue (mistral) | 72/91 (79 %) | 20/21 | 14/70 |
| Modèle + mots d'urgence | 72/91 (79 %) | 20/21 | 14/70 |

Chaque configuration a été mesurée deux fois, modèles rechargés avant
chaque série : résultats identiques. Un passage ultérieur, le modèle déjà
chargé, a donné pour le modèle de langue 43/54 (80 %) et 14 fausses alertes
sur le contrôle, 16 fausses alertes sur le développement : à température 0,
les réponses varient encore légèrement selon l'état du serveur.

Ce qu'il faut en retenir :

- **Les mots-clés ne suffisent pas pour les urgences** : 6 repérées sur 21,
  puis 6 sur 15. Un message comme « Ma voisine de 87 ans ne répond plus
  depuis trois jours » ne contient aucun mot d'alerte. Ils perdent aussi
  14 points de services justes sur le contrôle, dont le vocabulaire n'avait
  pas été anticipé.
- **Le modèle de langue oriente le mieux** (79 % puis 78 %) et repère la
  plupart des urgences, au prix de nombreuses fausses alertes (20 à 33 % des
  demandes ordinaires) : la consigne lui demande de pencher vers l'urgence,
  et le mot « URGENT » écrit par l'usager le trompe.
- **Avec un historique, la méthode des voisins est sérieuse** : sur le
  contrôle, 74 % de services justes, 13 urgences sur 15, 5 fausses alertes,
  en 7 secondes au lieu de 29. Son score sur le développement (56 %) est
  nettement plus bas : sur quelques dizaines de demandes, ces mesures
  varient beaucoup d'un corpus à l'autre.
- **Les demandes hors compétence de la mairie** sont le point faible du
  modèle (3/10 puis 2/6) : il préfère un service municipal plausible
  (le professeur de collège part aux « Écoles »).
- **Une urgence échappe aux quatre méthodes** : une carte d'identité à
  refaire pour un départ le lendemain matin. L'urgence liée à un délai est
  la plus difficile à repérer.
- La méthode combinée n'apporte qu'une urgence de plus, sur le contrôle,
  sans fausse alerte supplémentaire.

### Quand les voisins et le modèle sont d'accord

Les deux méthodes se trompent souvent sur des demandes différentes. Quand
elles proposent le même service, ont-elles raison ? Analyse faite après
coup, sur les tris déjà calculés (passage où le modèle donne 80 % sur le
contrôle) :

| | Contrôle (54) | Développement (91) |
|---|---|---|
| Même service proposé | 35 demandes (65 %), juste à **94 %** | 47 demandes (52 %), juste à **89 %** |
| Services différents | 19 demandes : modèle juste à 53 %, voisins à 37 % | 44 demandes : modèle juste à 68 %, voisins à 20 % |
| Urgent si l'une ou l'autre le signale | 14/15 urgences, 16/39 fausses alertes | 20/21 urgences, 20/70 fausses alertes |

Une organisation possible s'en déduit : les demandes où les deux méthodes
s'accordent (la moitié à deux tiers) sont transmises directement ; les
autres passent par un agent. Cette règle n'a aucun réglage, mais elle a été
pensée après avoir vu le premier corpus de contrôle : d'où le second.

### Second contrôle : 36 demandes nouvelles

Écrit après cette analyse, versé avant d'être mesuré (commit `a2c9de8`),
mesuré une seule fois, modèles rechargés :

| Méthode | Service juste | Urgences repérées | Fausses alertes |
|---|---|---|---|
| Mots-clés | 20/36 (56 %) | 3/11 | 2/25 |
| Plus proches voisins | 25/36 (69 %) | 10/11 | 3/25 |
| Modèle de langue | 24/36 (67 %) | 9/11 | 6/25 |
| Modèle + mots d'urgence | 24/36 (67 %) | 9/11 | 7/25 |

| Accord voisins / modèle | Second contrôle (36) |
|---|---|
| Même service proposé | 22 demandes (61 %), juste à **86 %** |
| Services différents | 14 demandes : voisins justes à 43 %, modèle à 36 % |
| Urgent si l'une ou l'autre le signale | **11/11 urgences**, 8/25 fausses alertes |

- **La règle d'accord tient, en moins bien** : 86 % de services justes quand
  les deux méthodes s'accordent (94 % au premier contrôle), soit environ une
  erreur sur sept. Signaler l'urgence dès que l'une des deux la voit ne
  laisse passer aucune urgence, au prix d'un tiers de fausses alertes.
- **Le modèle de langue fait moins bien ici** (67 %, contre 78 à 80 % au
  premier contrôle) : il envoie encore à la police municipale des dangers
  qui relèvent d'autres services (grue de chantier, lampadaire renversé,
  panier de basket décroché) et ne choisit jamais « hors compétence »
  (0 sur 4 : carte Vitale, professeur de lycée, remerciements, compteur qui
  fume). Ce sont les deux faiblesses déjà relevées ; aucune correction n'a
  été faite après cette mesure.
- **Les écarts entre corpus sont grands** (67 à 80 % pour le même modèle) :
  sur quelques dizaines de demandes, chaque cas difficile pèse lourd.

```sh
aiguilleur evaluer corpus/controle-2/demandes.jsonl --exemples corpus/developpement/demandes.jsonl --details
```

### Modèle + exemples : la méthode ajoutée en dernier

L'idée vient des mesures précédentes : les voisins et le modèle se trompent
sur des demandes différentes. On montre donc au modèle, pour chaque demande,
les 5 demandes déjà triées les plus ressemblantes (celles qu'utilise la
méthode des voisins). L'extrait justificatif doit toujours venir du message :
un extrait recopié d'un exemple est retiré.

La méthode a été ajoutée après les deux contrôles, mais aucun réglage n'y a
été fait : le nombre d'exemples (5) et la présentation ont été fixés avant
de mesurer, et chaque corpus a été mesuré une seule fois, modèles rechargés.
Les exemples viennent toujours du corpus de développement (sur lui-même, une
demande ne se voit jamais en exemple).

| Service juste | Développement (91) | Contrôle (54) | Second contrôle (36) |
|---|---|---|---|
| Plus proches voisins | 56 % | 74 % | 69 % |
| Modèle de langue | 79 % | 78 % | 67 % |
| **Modèle + exemples** | **79 %** | **81 %** | **81 %** |

| Urgences repérées / fausses alertes | Développement | Contrôle | Second contrôle |
|---|---|---|---|
| Modèle de langue | 20/21, 14/70 | 12/15, 13/39 | 9/11, 6/25 |
| **Modèle + exemples** | 20/21, **10/70** | **13/15**, **11/39** | 9/11, **4/25** |

- **Meilleure méthode sur les trois corpus**, ou à égalité : autant
  d'urgences repérées ou plus, et moins de fausses alertes partout.
- **Le gain ne vient pas des faiblesses connues** : les demandes hors
  compétence de la mairie restent mal reconnues (3/10, 2/6, 1/4) et la
  voirie ne progresse pas nettement. Il est réparti sur les autres
  services.
- **Le coût** : il faut un historique de demandes triées, comme pour les
  voisins, et le temps du modèle (0,7 seconde par demande).

```sh
aiguilleur evaluer corpus/controle-2/demandes.jsonl --exemples corpus/developpement/demandes.jsonl --methodes voisins,llm,llm+exemples
```

### Délais calculés par le code

Le module a été écrit en décembre 2026 d'après les urgences de délai
manquées. Il a été réglé sur les trois corpus ci-dessus et sur 140 demandes
d'un autre projet,
[guichet-agents-local](https://github.com/LeoPeyreCosta/guichet-agents-local) :
les chiffres suivants montrent ce qu'il change, pas ce qu'il vaut sur des
demandes nouvelles.

| Urgences repérées / fausses alertes, sans puis avec les délais | Développement (91) | Contrôle (54) | Second contrôle (36) |
|---|---|---|---|
| Mots-clés | 6/21 → 7/21, 2/70 | 6/15 → 7/15, 2/39 | 3/11 → 3/11, 2/25 |
| Plus proches voisins | 14/21 → 16/21, 9/70 | 13/15 → 14/15, 5/39 | 10/11 → 10/11, 3/25 |
| **Modèle + exemples** | 20/21 → **21/21**, 10/70 | 13/15 → 13/15, 11/39 | 9/11 → 9/11, 4/25 |

- **Aucune fausse alerte ajoutée**, et un gain modeste : une à trois
  urgences de plus par méthode sur 47. La plupart des urgences sont des
  dangers, pas des délais.
- Les services ne changent pas. D'un jour à l'autre, le modèle en déplace un
  ou deux : 42/54 sur le contrôle ce jour-là, 44/54 le 26 novembre.

**Sur 60 demandes neuves**, celles du second contrôle de
guichet-agents-local, versées avant d'être mesurées et passées une seule
fois (version `9c4da47`) : le calcul signale 3 demandes, toutes réellement
urgentes, dont une déclaration de naissance que le modèle ne voyait pas. Il
en a manqué une qu'il aurait dû trouver, un refus d'inscription électorale :
le message disait « nous sommes mardi 15 », sans le mois, et le code n'en
retenait que « mardi ». Cette tournure est lue depuis. Trois autres délais
ne sont pas dans sa liste. Au total, la chaîne repère autant d'urgences avec
et sans lui sur ce jeu, 12 sur 14, parce que le modèle en a manqué une de
plus dans la seconde passe.

```sh
aiguilleur evaluer corpus/controle/demandes.jsonl --exemples corpus/developpement/demandes.jsonl --methodes mots-cles,voisins,llm+exemples
```

### Ce qui a changé pendant la mise au point

Sur le corpus de développement :

| Étape | Service juste | Urgences repérées | Fausses alertes | Extraits retirés |
|---|---|---|---|---|
| Voisins avec nomic-embed-text | 30/91 (33 %) | 6/21 | 4/70 | – |
| Voisins avec bge-m3 | 51/91 (56 %) | 14/21 | 9/70 | – |
| Modèle, première consigne | 69/91 (76 %) | 20/21 | 19/70 | 71/91 |
| Modèle, consigne précisée (retenue) | 72/91 (79 %) | 20/21 | 14/70 | 1/91 |
| Modèle, sans « en cas de doute, urgent » | 73/91 (80 %) | 19/21 | 13/70 | – |

- `nomic-embed-text`, entraîné surtout sur de l'anglais, ne sépare pas les
  demandes françaises : il juge « un trou dans la chaussée » plus proche
  d'une demande d'acte de naissance que d'une plaque d'égout manquante.
  bge-m3, multilingue, corrige ce défaut.
- La première consigne demandait une « justification » : le modèle
  rédigeait ses propres explications (« La demande concerne… »), que la
  vérification retirait presque toutes. En demandant un « extrait » à
  recopier, et en précisant le périmètre des services (danger sur la voie
  publique, compétences extérieures à la mairie), le problème disparaît.
- Retirer « en cas de doute, urgent » n'économise qu'une fausse alerte et
  coûte une urgence : la règle est gardée.

## Garanties

- **Les messages restent sur la machine.** Ils ne sont envoyés qu'au serveur
  Ollama indiqué par `--url` (par défaut `http://127.0.0.1:11434`). Si
  `--url` désigne une autre machine, ils y transitent : à réserver à un
  serveur maîtrisé.
- **Sorties hors du dépôt.** Le `.gitignore` exclut `demandes/` et
  `*.tri.csv`.
- **Une proposition, pas une décision.** L'outil propose un service et une
  urgence ; un agent valide. Voir les limites.

## Installation

Prérequis : Python 3.10 ou plus récent, [Ollama](https://ollama.com).

```sh
git clone https://github.com/LeoPeyreCosta/tri-demandes-local.git
cd tri-demandes-local
python -m pip install -e .
ollama pull mistral    # modèle de langue (4,4 Go)
ollama pull bge-m3     # embeddings multilingues, pour la méthode « voisins » (1,2 Go)
```

## Utilisation

```sh
# Trier un fichier : CSV avec une colonne « texte » (et « id » facultative), ou JSONL
aiguilleur trier demandes.csv
#   → demandes.tri.csv : service, urgence, extrait justificatif, détail ;
#     séparateur point-virgule, s'ouvre directement dans un tableur

# Avec un historique de demandes déjà triées : « modèle + exemples » par défaut
aiguilleur trier demandes.csv --exemples demandes-deja-triees.jsonl

# Date de réception des messages, pour le calcul des délais : une colonne
# « reception » (AAAA-MM-JJ) dans le fichier, ou la même pour tous
aiguilleur trier demandes.csv --reception 2026-12-15

# Une autre méthode
aiguilleur trier demandes.csv --methode mots-cles
aiguilleur trier demandes.csv --methode voisins --exemples demandes-deja-triees.jsonl

# Comparer les méthodes sur des demandes annotées
aiguilleur evaluer corpus/controle/demandes.jsonl --exemples corpus/developpement/demandes.jsonl --details
```

## Limites

- **Pas un service d'urgence.** Un danger immédiat relève du 112, du 17 ou
  du 18 ; l'outil aide à ne pas laisser dormir un message urgent dans une
  boîte de réception, il ne remplace pas un appel.
- **Corpus petits, écrits et annotés par une seule personne.** Les messages
  sont plus propres que de vrais messages d'usagers, et certaines
  annotations se discutent (le guide les signale). Sur 54 demandes, une
  demande vaut près de deux points : les écarts de quelques points entre
  méthodes ne sont pas significatifs.
- **Un seul modèle de langue** (mistral 7B) a été mesuré ; un modèle plus
  gros orienterait probablement mieux, au prix du temps et de la mémoire.
- **Fausses alertes nombreuses** avec le modèle de langue : un agent doit
  relire les demandes signalées urgentes, ce qui est le but, mais il en
  relira beaucoup.
- **Dix délais légaux seulement**, ceux que des demandes courantes mettent
  en jeu, recopiés des fiches de service-public.fr en décembre 2026 : ils
  peuvent changer, et les autres délais ne sont pas vus. Sans date de
  réception ni jour écrit dans le message, « vendredi » ne suffit pas à
  compter.
- **Une demande, un service.** Un message qui mélange deux sujets est
  envoyé au service principal.
- **Texte seul, en français.** Pas de pièce jointe, de photo ni de
  message vocal.

## Matériel

Mesures faites sur une carte graphique NVIDIA RTX 3080 (10 Go), Windows 11,
Python 3.13, avec Ollama 0.40.12 :

- `mistral` 7B quantifié (Q4_K_M, 4,4 Go) : environ 0,5 seconde par
  demande, 0,7 avec les exemples ;
- `bge-m3` (567 millions de paramètres, 1,2 Go) : 7 secondes pour
  145 textes (les 91 exemples et les 54 demandes), chargement du modèle
  compris ;
- mots-clés : instantané, sans modèle ni carte graphique.

Ces durées ont été mesurées après avoir remplacé `localhost` par
`127.0.0.1` dans l'adresse d'Ollama : sous Windows, `localhost` essaie
d'abord l'IPv6 (`::1`), où Ollama n'écoute pas, et chaque requête perdait
environ 2 secondes (2,7 secondes par demande au lieu de 0,5). Les trois
corpus ont été re-mesurés à cette occasion, modèles rechargés : résultats
identiques à ceux publiés plus haut, pour les cinq méthodes.

**Des résultats liés à ce matériel.** Les mesures ont été faites avec les
moyens disponibles : une seule carte graphique grand public de 10 Go, et des
modèles de taille modeste qui tiennent dans cette mémoire (`mistral` 7B quantifié, 4,4 Go, et `bge-m3`, 1,2 Go).
Une installation professionnelle, avec plus de mémoire graphique, permettrait
de faire tourner des modèles plus grands, dont on peut attendre de meilleurs
résultats ; ce gain n'a pas été mesuré ici.

## Structure

```text
src/aiguilleur/
  services.py     services, périmètres, mots-clés, définition de l'urgence
  demandes.py     lecture des demandes (CSV, JSONL), normalisation du texte
  mots_cles.py    méthode 1
  voisins.py      méthode 2 (embeddings bge-m3 via Ollama)
  llm.py          méthode 3 (mistral via Ollama), extrait vérifié, méthode combinée
  delais.py       échéances écrites et délais légaux, sans modèle
  evaluation.py   service juste, urgences repérées, fausses alertes
  __main__.py     ligne de commande
tests/            tests unitaires (sans GPU ni modèle)
corpus/           demandes fictives annotées et guide d'annotation
```

## Tests et qualité

```sh
python -m pip install -e ".[dev]"
python -m pytest --cov
```

58 tests, sans GPU ni réseau : de faux clients remplacent Ollama, et le
contrat avec lui (schéma, plafond de longueur, cache, requête d'embeddings)
est vérifié sur des réponses simulées. La CI (Python 3.10 à 3.13) exécute
aussi une analyse statique (pyflakes), une vérification des types (mypy) et
exige au moins 85 % de couverture (91 % aujourd'hui).

## Projets liés

Quatre outils d'IA locale, construits et évalués de la même façon (corpus
fictifs annotés, corpus de contrôle versé avant la mesure) :

- [rag-local-souverain](https://github.com/LeoPeyreCosta/rag-local-souverain) :
  interroger ses documents internes, avec une interface web accessible ;
- [pseudonymisation-locale](https://github.com/LeoPeyreCosta/pseudonymisation-locale) :
  masquer les données personnelles d'un document ;
- [compte-rendu-local](https://github.com/LeoPeyreCosta/compte-rendu-local) :
  transcrire une réunion et en rédiger le compte rendu ;
- tri-demandes-local (ce dépôt).

Ce dépôt est l'une des trois briques de
[guichet-agents-local](https://github.com/LeoPeyreCosta/guichet-agents-local),
qui enchaîne pseudonymisation, tri et recherche dans les fiches de
service-public.gouv.fr pour traiter les messages adressés à une mairie
(orchestration LangGraph, serveur MCP, validation humaine avant tout
envoi).

## Licence

MIT
