# La console d'Eregion

Conception du 26/10/2026, session War Room. **Décidé par Jonathan le 26/10**, question par question.
**UI-1 construit et déployé sur Imladris (anciennement H0) le 26/10** (#209, #210, #212, #216) ; **UI-2 construit le 27/10** (#206), définitions décidées le 27/10.
**Dagorlad (§7) : conception du 30/10**, ses trois questions tranchées par Jonathan le 30/10 ; **le Board construit le 30/10** (DG-a, première partie).
Ce document sert aux sessions qui implémentent : le lot UI-1 (le socle, #205), le lot UI-2 (les cinq
indicateurs, #206), et le lot d'Annatar et de Gothmog qui vérifie, avant chaque run, que Glorfindel
tourne.

## 0. Décisions

| Question | Choix de Jonathan | Écarté |
|---|---|---|
| Organisation | **console Eregion, une section par agent** : Overview, Glorfindel, Annatar, Gothmog, Config | console Glorfindel à sections par question (Defense, Proof, Config) ; renommer seulement l'atelier |
| Page d'arrivée | **`/` = Overview**, l'accueil d'Eregion : les cinq indicateurs, les cartes à juger, le dernier run de chaque injecteur, la watch | `/` = Glorfindel |
| Navigation | **les noms seuls** ; le rôle au survol et dans le titre de chaque page | nom et rôle ; rôle seul |
| Commande et jeton | **`eregion console`** ; `glorfindel war-room` reste un alias caché. Jeton **`EREGION_CONSOLE_TOKEN`**, avec repli sur `GLORFINDEL_WARROOM_TOKEN` | `glorfindel console` ; ne rien changer |
| Code | **un paquet `eregion_console/`**, hors de `glorfindel/` | garder dans `glorfindel/` |
| Glorfindel et les injecteurs | **Glorfindel est toujours présent : c'est le produit de base. Annatar et Gothmog l'exigent**, et s'y ajoutent l'un, l'autre ou les deux. Dans un SaaS (1.x), ce seraient des packs | des injecteurs sans Glorfindel |
| Comment l'imposer | **vérifié avant d'agir**. Sans battement de la watch, Annatar et Gothmog refusent avant tout appel au cloud. `--without-glorfindel` permet un run de développement, et le rapport l'inscrit | règle produit seulement ; aucune dérogation |
| Sections affichées | **Glorfindel toujours. Annatar et Gothmog détectés automatiquement** ; `--sections` / `EREGION_CONSOLE_SECTIONS` l'emporte | toujours explicite ; toujours toutes |
| Injecteur absent | **onglet grisé**, qui mène à une page d'installation | onglet caché ; rien |
| Verdict | **seulement dans TO JUDGE**. La carte de la VM garde Approve & execute, Ack et Cmd, et un lien « to judge ▸ » ; depuis JUG6 (29/11), dans TO JUDGE et dans la fenêtre de sa VM, la même carte (plus bas) | aux deux endroits |
| Heure | **UTC partout**, avec la mention « UTC » | heure locale ; les deux |
| Lots | **UI-1** : le socle, les sections modulaires et les corrections de doublons. **UI-2** : les cinq indicateurs. **Un lot Annatar et Gothmog** pour la vérification avant d'agir | un seul lot ; trois lots UI |
| Carte sur un NSG (#248) | **une tuile NSG**, dans la rangée des VM : son nom, son groupe de ressources, ses cartes ; ni mode, ni sauvegarde, ni Snapshot | sous le nœud PROTECT ; garder la tuile de VM |
| Ce que Glorfindel a fait seul (#248) | **une ligne verte sur la tuile, 24 h** : la note d'une carte qu'il a résolue lui-même (A3 : règle orpheline retirée) | dans le fil en direct ; rien dans la console |
| Le drill d'une campagne d'Annatar dans Dagorlad (DG-e, 04/11) | **A, le drill écrit à côté du manifeste, puis « Import YAML »** : `annatar campaign plan` (sur Orodruin, qui n'écrit jamais les drills de la console) écrit le drill de la campagne et l'affiche ; Dagorlad le relit par le lecteur exact et le pose sur le tableau, sans rien écrire ; « Save as drill » le garde, auteur annatar. `campaign run` garde son exécution | B : le drill écrit seul, sans import ; C : `campaign run` par le chemin des demandes (un second lot) |
| Les blocages d'une VM (CON-K, 03/11) | **A, un résumé et une fenêtre** : repliée ou dépliée, la carte dit « BLOCKED ×N IPs · newest … · oldest … » ; dépliée, elle garde la dernière décision (son raisonnement) et « Manage the N blocks ▸ », qui ouvre la fenêtre : tous les blocages, du plus récent au plus ancien, filtrables, chacun avec « Extend to subnet » et « Unblock ». Un seul blocage : montré avec ses boutons, sans fenêtre | B : les trois plus récents et « and N more » ; C : une liste repliable qui défile dans la carte |
| Une VM sans NSG sur sa carte (IPS2, #950, 19/11, sur une maquette) | **ses adresses, une puce « NO NSG », l'IP publique d'une carte réseau sans NSG en rouge** | les adresses seules, sans signal |
| La raison d'une IP publique illisible (IPS2, #950, 19/11, sur une maquette) | **un code dans l'audit, un libellé anglais dans la console**, les mots d'origine au survol | garder le français tel quel |
| Les adresses d'une VM sur sa carte (IPS1, #931, 19/11, sur une maquette) | **A, une ligne sous le nom, repliée comme dépliée** : les IP privées (quatre, puis « +N »), puis la publique derrière 🌐, en jaune ; une adresse se copie d'un clic ; dépliée, le détail par carte réseau et l'âge de la lecture ; « ip — » et pourquoi quand l'audit NSG a échoué. **Un seul lot**, privées et publiques | B, une puce « PUBLIC » seule, les adresses sur la carte dépliée ; C, la carte dépliée seulement ; deux lots (les privées d'abord) |
| Un audit illisible (TOPO1b, #949, 19/11, sur une maquette) | **une bande au-dessus des cartes** : « Readiness audit not read », sa raison, et l'heure du dernier bon audit quand il est gardé | « ip ? » et « ? ? ? » sur chaque carte |
| Le clic sur une adresse d'une carte repliée (TOPO1b, #949, 19/11, sur une maquette) | **A, il copie** l'adresse, comme IPS1 l'a fait ; le nom et la rangée du mode déplient | B, tout clic déplie (copier depuis la carte dépliée) ; C, les adresses en bas de la carte |
| L'identité d'une VM sur sa carte (VMI1, #971, 20/11, sur une maquette) | **A, au survol du nom et dans un bloc de la carte dépliée** : le nom, le groupe, l'abonnement, l'espace de détection, le battement, l'ID ; chaque champ se copie d'un clic sur la carte dépliée ; le nom déplie toujours | B, un ⧉ près du nom qui copie l'ID ; C, un clic sur le nom copie le nom |
| La page Glorfindel sur un téléphone (MOB4, #972, 20/11, sur une maquette) | **A, un onglet par section sous 760 px** : To judge, Infra, Feed, une section à la fois ; par défaut To judge quand des cartes attendent ; l'infra empilée, sans les fils ; l'en-tête sur une ou deux lignes. **La page Glorfindel et l'en-tête d'abord**, Overview et Dagorlad ensuite | B, tout empilé et replié ; C, l'infra seule, To judge derrière un bouton ; toutes les pages dans le même lot |
| Le tableau de Dagorlad sur un téléphone (MOB5, #975, 20/11, sur une maquette) | **A, trois onglets sous 760 px** : Red, Targets, Plan ; une carte rouge prise ouvre Targets sous un bandeau, un fil tiré ouvre le plan ; sans les fils dessinés ni la poignée | B, une colonne empilée ; C, le tableau en lecture seule sur un téléphone |
| La vue Runs sur un téléphone (MOB5, #975, 20/11, sur une maquette) | **trois onglets** : Windows, Campaigns, Coverage ; **les lignes de la matrice repliées** sur deux lignes | les colonnes empilées ; la matrice qui défile de côté |
| Juger plusieurs cartes, la confirmation (JUG3, #980, 20/11, sur une maquette) | **A, un récapitulatif avant d'écrire** : le nombre de cartes par règle, la note ; rien n'est écrit avant « Judge N … » | B, seulement à partir de 3 cartes ; C, aucune : on applique tout de suite |
| Un groupe « ×N » qui mêle des règles (JUG3, #980, 20/11, sur une maquette) | **A, sa fenêtre rangée par règle**, « select this rule » et « select all » ; une sélection de plusieurs règles le dit (« ⚠ N rules in the selection ») | B, une seule règle à la fois ; C, aucune différence |
| Juger plusieurs cartes sur un téléphone (JUG3, #980, 20/11, sur une maquette) | **A, comme sur l'écran, au doigt** : une case de 20 px dans une zone de 44 × 44 px, la barre au pied de la liste, sa note en 16 px, ses verdicts à 44 px | B, une par une sur un téléphone |
| La barre de « N selected » (JUG13, #2186, 23/12, Jonathan sur deux captures) | **deux lignes** : le compte, la note et « clear », puis les boutons, les verdicts et Ack et Skip, qui ne passent à la ligne qu'entre eux | la note et les boutons sur une même ligne qui se replie (avant) |
| Une carte qui échoue au milieu d'un lot (JUG3, #980, 20/11, sur une maquette) | **A, continuer, puis dire carte par carte** : jugée et acquittée, jugée mais pas acquittée, pas jugée (restée cochée) | B, s'arrêter à la première erreur ; écartée d'emblée : « tout ou rien » (une route qui juge un lot d'un coup côté serveur, une carte jugée ailleurs ferait échouer les autres) |
| La carte du disjoncteur du modèle, invisible (MBV1, #1175, 25/11, sur une maquette) | **A, sur le nœud GLORFINDEL** : une bande rouge qui ouvre les cartes de la watch, chacune avec sa raison entière, ses étapes et son Ack ; au téléphone, dans l'onglet Infra | B, une bande au-dessus de la carte de l'infra (elle doublerait celle de TOPO1b) ; C, une tuile « the watch » parmi les VM |
| La carte du disjoncteur dans l'en-tête (MBV1, #1175, 25/11, sur une maquette) | **A, une pastille « ⚡ model breaker ×N »** près de « watch », sur toutes les pages, tant qu'une carte est ouverte ; un clic mène à ses cartes | B, la page Glorfindel seulement |
| Le titre d'une carte de détection cloud (RTT1, #1174, 25/11, sur une maquette) | **A, déclaré par la règle**, porté par la carte (`rule_title`) ; le type et ses gardes ne changent pas ; une règle sans titre, une carte d'avant : le titre neutre de la famille | B, un type de carte de plus (`identity_signin`, 22 lectures du type dans 11 fichiers) ; C, un titre neutre pour toutes |
| Les cartes concernées (RTT1, #1174, 25/11, sur une maquette) | **A, les onze règles** : les quatre d'Entra ID et les sept du plan de contrôle | B, Entra ID seulement |
| La langue des titres (RTT1, #1174, 25/11, sur une maquette) | **tout en anglais**, la console, Discord et le CLI, les titres comme les messages (ENG1 pour le reste ; la doc reste en français) | deux titres par règle, anglais et français ; Discord et le CLI neutres |
| Les fils d'une carte qui attend (LEG1, #1181, 25/11, sur une maquette) | **la couleur dit l'action, le trait dit l'état** (proposé par Jonathan) : rouge isoler ou une vérification ratée, orange bloquer, vert restaurer, bleu ce que la détection demande, violet une autre carte ; pointillé qui coule du module vers la tuile tant qu'un humain doit agir, plein une fois fait ; une action prise seule, sans pointillé | un seul fil violet pointillé pour toute carte ; les cinq couleurs gardées telles quelles, nommées ; les cinq couleurs en pointillé fixe |
| Une VM isolée, une restauration (LEG1, #1181, 25/11) | **rouge partout pour une VM isolée** (son fil, son point, sa bordure), **vert partout pour une restauration** (la couleur de RECOVER ; la tuile verte qui pulse) | le fil orange d'une VM isolée ; une restauration cyan puis bleue |
| Une carte Entra ID ou du plan de contrôle (LEG1, #1181, 25/11) | **le fil bleu de DETECT**, épais et qui coule tant qu'un verdict attend ; la bordure bleue | le violet depuis PROTECT (un défaut) ; un jaune « détection à juger » |
| Ce que la légende dit des tuiles (LEG1, #1181, 25/11, sur une maquette) | **une ligne « Tiles »** : le point gris, la bordure qui pulse, la bordure pointillée | le point gris seulement |
| La tuile Entra ID et celle du plan de contrôle (IDT1, #1182, 25/11, sur une maquette) | **toujours là tant que leurs règles tournent**, comme une VM, en tête de la rangée, reliées à DETECT seulement ; leur santé par le point : rouge un relevé en erreur, gris des journaux muets (le seuil de la watch, LOGF1), vert sinon ; dépliées comme une VM | la tuile seulement avec une carte, comme avant ; sous DETECT, comme un second backend |
| Plusieurs abonnements sur la carte (GRP1, #1189, 25/11, sur une maquette) | **un sélecteur « group by »** au-dessus de la carte : none (par défaut), subscription, resource group, le choix gardé dans le navigateur ; regroupée, une file par abonnement ou par groupe ; une tuile d'un autre abonnement que celui de la watch **hors de portée** : pointillé, puce OUT OF REACH · DETECT ONLY, aucun fil de PROTECT, aucun bouton qui écrit dans Azure, ses cartes se jugent | des cadres permanents par abonnement et par groupe (A) ; une simple puce par tuile (C) ; un profil gardé sur le serveur |
| La carte des grands parcs (TBL1, #1230, 26/11, sur une maquette) | **un tableau à côté des tuiles**, au téléphone et à toutes les largeurs : une ligne par tuile, ses trois modules en pastilles ; **plusieurs lignes ouvertes à la fois**, une ligne ouverte montrant la tuile entière (la condition de Jonathan) ; ce qui demande l'œil s'ouvre seul ; les totaux filtrent ; le choix gardé dans le navigateur ; **le tableau par défaut au téléphone**, quelle que soit la taille du parc (Jonathan, 26/11 : la vue à 360° sera celle du grand écran, SKY1) ; la pieuvre reste la vue par défaut sur grand écran d'ici là | les rails (un bus), les couloirs de nage, les prises (écartés) ; un tableau qui n'ouvre qu'une ligne à la fois |
| La carte vue à 360° (SKY1, #1236, 26/11, sur une maquette) | **une troisième vue, celle du grand écran par défaut** : Glorfindel en un seul nœud, son cercle en trois arcs nommés, ses backends en satellites tirés de leur arc (les workspaces, **les NSG eux-mêmes**, les coffres), d'autant plus gros qu'ils servent ; l'infra en **systèmes qui suivent « group by »** (un soleil par resource group ou par abonnement, une étoile par ressource sans groupe), l'Entra ID et le plan de contrôle de la taille d'un soleil ; un fil ne s'allume que lorsqu'il se passe quelque chose ; au clic, **la tuile elle-même** ; les cartes de la watch en ondes rouges dans le cercle | les étoiles « là où on agit » (elles bougent à chaque incident) ; quatre nœuds au centre ; un « network control » à la place des NSG ; une fiche réinventée à la place de la tuile |
| Les fils de la pieuvre, lisibles (FOC1, #1231, 26/11, sur une maquette) | **le focus au survol** : la tuile survolée reste nette, les autres s'estompent à environ 30 %, ses fils passent au premier plan, un peu plus épais ; le survol d'un backend allume ses tuiles ; le clavier aussi ; environ 120 ms de délai ; rien pendant un glisser, une fenêtre, ni au téléphone | les prises (écartées) ; l'épingle du focus (à revoir après usage) |
| La pieuvre, la vue en tuiles (OCT1, #1240, 26/11) | **retirée** : la carte est la vue à 360° et le tableau, au téléphone, sur un petit et un grand écran (« la 360°, c'est la pieuvre à l'échelle ») ; la tuile reste, dans la ligne ouverte du tableau et le panneau de la 360° | la garder au choix, non maintenue ; la ranger en colonnes indépendantes (une maçonnerie, comparée sur une maquette) |
| Le panneau de la 360° (SKY4, #1249, 26/11, sur la maquette) | **une carte flottante au clic** : au calme, rien à droite, la 360° prend toute la largeur et chaque satellite dit sous son nom ce que dit le bloc de son module ; un clic ouvre la tuile entière à côté de ce qu'on a cliqué, du côté opposé au centre, jamais sur Glorfindel ; au téléphone, sous le cercle | un tiroir rangé dans un coin ; le panneau sous le cercle ; le panneau à droite (avant) |
| La taille du centre de la 360° (SKY4, #1249, 26/11, sur la maquette) | **elle suit le parc** : l'anneau de Glorfindel et ses satellites grandissent pour un petit parc (140 % à 5 ressources ou moins), se resserrent pour un grand (80 % dès 35), la taille d'avant à 25 | une taille fixe |
| La tuile de la 360° au téléphone (SKY5, #1257, 27/11, sur une maquette) | **une feuille qui monte du bas** : à mi-hauteur (55 %), le ciel assombri au-dessus, puis presque plein écran (92 %) tirée vers le haut ; tirée vers le bas au-delà d'un tiers ou d'un geste vif, fermée ; sa tête entière se tire ; son contenu défile à l'intérieur | presque plein écran d'un coup ; un aperçu à 30 % ; la carte sous le cercle et la page qui défile (SKY4) |
| La watch dans l'en-tête (HRT1, #1272, 27/11) | **plus dans l'en-tête** : la watch se dit là où Glorfindel est dessiné — le cœur de la 360°, le nœud GLORFINDEL du tableau, la ligne GLORFINDEL d'Overview, la carte GLORFINDEL de Dagorlad —, d'une seule lecture | l'en-tête garde la watch partout ; l'en-tête sans la watch sur la page Glorfindel seulement |
| Le return channel (HRT1, #1272, 27/11) | **Overview et Dagorlad** : la ligne CHANNELS d'Overview (son « published beat »), la carte GLORFINDEL de Dagorlad, ses runs en dépendent ; plus dans l'en-tête, ni sur la page Glorfindel | partout sous le cœur ; l'en-tête le garde |
| La vue Runs (HRT1, #1272, 27/11, à la relecture) | **une ligne GLORFINDEL en tête de la vue Runs** : V1, la watch et le return channel, dans les mots de la carte du Board | rien dans la vue Runs ; seulement la carte du Board |
| La 360° sur ordinateur (SKY6, #1268, 27/11, sur une maquette) | **les listes dans le ciel** : plus de colonne ; le fil en haut à gauche, To judge en haut à droite, au bord ; la légende en bas à gauche, aussi large que le cercle le permet ; une fenêtre presque carrée les range dans les coins (le cercle à droite depuis SKY7), une fenêtre haute sous le cercle ; le ciel tient dans la fenêtre | la colonne de 390 px et le ciel en hauteur automatique (un 34″ coupait le cercle) ; une bande sous le ciel ; contre le cercle, tout à gauche, aux bords |
| Un clic sur une ligne ou une cible (SKY6, #1268, 27/11) | **la bulle, à l'emplacement de la cible** : son état, ce qui y attend avec les boutons de sa tuile, « open its card ▸ » vers la carte de SKY4 ; un satellite, un soleil ou un module ouvrent leur carte | la carte entière d'emblée ; la carte dans une marge fixe |
| La bulle d'elle-même (SKY6, #1268, 27/11) | **si un humain doit agir** : un événement qui laisse une carte à juger ou à approuver, une minute, jamais quand quelque chose est épinglé | à chaque événement ; jamais |
| « group by » et les bandeaux (SKY6, #1268, 27/11) | **tout dans le ciel** : « group by » dans la ligne INFRASTRUCTURE, les bandeaux en haut du ciel, entre le fil et To judge | les bandeaux au-dessus du ciel |
| Juger plusieurs cartes dans le ciel (SKY6, #1268, 27/11) | **les cases de JUG3, telles quelles** : la même liste, déplacée dans le ciel ; une isolation à approuver se coche comme les autres (son verdict l'acquitte, comme son bouton) | un lien vers le tableau ; une isolation à approuver non cochable (retiré : cela changeait JUG3) |
| La largeur du fil dans le ciel (SKY7, #1282, 27/11) | **jusqu'à l'anneau** : le fil aussi large que ses lignes, court de To judge ; chaque ligne s'arrête à l'arc dessiné et aux étiquettes réellement là, à sa hauteur | la fin du nom (« …gondolin », l'heure sans les secondes) ; des mots courts pour l'action (« release », « block IP ») |
| Un petit écran (SKY7, #1282, 27/11, sur un prototype dans la console) | **le cercle à droite, les trois à gauche** : là où le cercle centré laisse moins de 300 px de chaque côté, le cercle se cale à droite ; To judge en haut, le fil dessous, la légende en bas | le cercle centré, les trois dans ses coins (SKY6) |
| Un fil long sur un petit écran (SKY7, #1282, 27/11) | **le plus de lignes vues, le cercle un peu plus petit s'il le faut** : le fil descend jusqu'à la légende ; le cercle jusqu'à 10 % plus petit, pour que 420 px (la marge de la liste comprise) restent libres à côté de sa plus grande largeur | des lignes toujours entières, le fil plus court ; le fil jusqu'à la légende, les noms coupés au milieu |
| Le nom des VM dans le ciel (SKY7, #1282, 27/11, sur Imladris) | **le nom entier partout** : son nom Azure, celui que trouve le portail, dans les étiquettes du ciel et dans le fil, comme la bulle, To judge et la carte ; « vm- » ne se coupe plus (SKY1 le coupait, sans que ce soit décidé ni écrit). Depuis SKY25, un repli : coupé, entier au survol, là où une liste ou le bord de la vue le couvrent. Une étoile seule passe d'abord de l'autre côté, coupée seulement si aucun des deux ne la tient ; une planète ou un soleil, qui ne tournent pas, se coupent à leur place | court partout dans le ciel ; court sur les étiquettes seules |
| Les trois vues de la 360° (SKY8, #1288, 27/11, sur Imladris) | **dessinées pareil** : un seul anneau dans « none », « subscription » et « resource group », les noms des secteurs dessus ; Entra ID et le control plane à leur taille de vue groupée (1,8×, leur halo) dans les trois | « none » un peu plus large (l'orbite + 56) ; Entra ID et le control plane en étoiles en « none » |
| La tuile dépliée (SKY10, #1290, 27/11, sur une maquette, question par question) | **lue du haut** : la priorité et le mode en menus (la priorité en lecture seule jusqu'à CFG5) ; Group, Subscription, Resource id (un clic copie) ; Backup, Compute, Detection, NSG ; le réseau résumé sur la ligne NSG, déplié en tableau NIC / NSG / IP (un clic copie une IP), qui défile au-delà de cinq cartes réseau ; un trait, puis ce qui attend | les deux pastilles et le menu MODE du bas ; la ligne d'IP et le bloc des cartes réseau ; « 3 NSGs across NICs ▸ » ; la section BACKUP en bas |
| La carte du ciel (SKY10, #1290, 27/11) | **la tuile est la carte** : plus de « THE TILE », plus de cadre autour, la croix dans le coin de la tuile, pas de ▾ (elle ne repliait rien) | le panneau et son titre autour de la tuile |
| Le résultat d'un jugement groupé (JUG4, #1298, 29/11, sur Imladris) | **seul après 10 s, toujours** : il part seul, quoi qu'il dise (une carte non jugée reste cochée), ou à sa croix ; dans le ciel, dans le flux de la liste, jamais sur une carte | seul si tout a réussi ; seulement par la croix ; jusqu'au jugement suivant (avant) |
| Détails et To judge (JUG6, #1304, 29/11, sur une maquette) | **une seule fenêtre par VM, « details »**, qui juge aussi : « details ▸ » sur la tuile et dans la bulle, et une ligne de To judge, l'ouvrent sur la carte cliquée ; plus de « to judge ×N » ni de fenêtre par carte, plus de verdicts dans la bulle | garder les verdicts dans la bulle ; garder « to judge ×N » à part, « details » ne faisant que lire |
| Passer une carte (JUG6, #1304, 29/11, sur Imladris) | **un Skip dans To judge** : vue, jamais jugée, elle sort de To judge ; jamais un verdict, la mémoire n'en lit rien | l'Ack seul, la carte restant à juger |
| L'Ack d'une carte (JUG6, 29/11, sur la maquette) | **avec les autres réponses**, sur la même ligne : les verdicts, puis après un trait ce qui ne juge pas maintenant, Ack (vue, jugée plus tard) et Skip ; l'Ack d'un groupe seulement là où rien n'est à juger | l'Ack sur le groupe ; dans la tête de la carte |
| Aider à juger (JUG6, 29/11 : « très clair pour les décisions à donner à l'utilisateur, ça fait l'adoption ») | **les quatre** : la question de la carte en clair, une ligne « Glorfindel » même quand il n'a rien fait, le sens de chaque réponse sous son nom, le bilan de sa règle tel que le rapport le compte | sans le bilan (il pourrait faire répéter les verdicts d'avant) ; la question seule |
| Les garde-fous (GRD1, #1364, 30/11, sur Imladris puis sur une maquette) | **une section GUARDRAILS**, au rang de To judge et du fil : « tout ce qui borne ou relâche » — les disjoncteurs des actions (réel, exercices), le budget du modèle, puis en jaune RELAXED BY YOU (les exceptions acceptées, les exclusions) ; son titre dit l'état d'un mot, en couleur ; chaque ligne sa jauge et ce qu'elle fait ; plus aucun bandeau du disjoncteur ni de la porte en haut du ciel | les disjoncteurs seuls ; disjoncteurs et budget sans ce qui relâche |
| Les garde-fous au téléphone (GRD1, 30/11) | **un quatrième onglet**, « Guardrails », son badge rouge quand un garde-fou saute | dans Infra, sous le cercle ; sous To judge |
| Le groupe et son soleil (SKY11, #1435, 01/12, sur maquette) | **le groupe est son soleil**, groupé par resource group : la carte posée sur le groupe ne fait plus un second corps à côté ; le soleil n'a **plus d'anneau**, son cœur dit le groupe dans le code de tout corps (vert au repos, bleu quand sa carte attend un verdict, violet une autre carte) et sa ligne dit ses VM en mots (« 2 resources · 2 blocked · the group: 1 to judge ») ; groupé par abonnement ou pas du tout, le corps seul du groupe reste | le cœur jaune et l'anneau du pire (avant) ; le cœur gris au repos (vu sur la maquette) |
| Les fils du ciel (SKY11, #1435, 01/12, sur maquette) | **d'un seul arc** : un fil tourne et s'éloigne d'un même geste, jamais plus près du centre que ses deux bouts ; depuis l'anneau de Glorfindel, il sort d'abord | sortir jusqu'à son orbite, la suivre, rentrer (le « S » d'avant, « un effet un poil bizarre ») |
| Le NSG et son satellite (SKY13, #1483, 02/12, sur maquette) | **le NSG est son satellite** : la tuile d'un NSG (une carte posée sur le NSG) que l'inventaire connaît — il gouverne une VM, à portée — ne fait plus une planète à côté de son satellite de PROTECT, dans les trois vues ; le satellite dit la carte **dans son cœur**, dans le code de tout corps (bleu un verdict attend, violet une autre carte, sa couleur de module au calme), son anneau reste jaune, et sa ligne compte les cartes à juger du NSG (« 2 VMs · the NSG: 4 to judge ») ; un clic sur lui, quand une carte attend, épingle le NSG ; un NSG inconnu de l'inventaire ou hors de portée garde sa planète | un halo bleu autour du satellite ; les mots seuls ; la planète à côté (avant : écrit par SKY1, jamais décidé) |
| Le fil d'une carte sur un NSG (SKY13, #1483, 02/12, sur maquette) | **vers le satellite aussi** : il va à ce dont parle la carte, comme le fil d'une carte de groupe va au soleil ; les VM que le NSG couvre gardent le leur (la même carte, AL1c) | vers les VM seules (une carte qui ne nomme aucune VM n'aurait plus de fil) |
| Le bandeau de la watch (SKY12, #1456, 02/12, sur maquette) | **il nomme ses cartes** : « ⚠ the watch: logs silent », dans le ciel et sur le nœud GLORFINDEL (« ⚡ MODEL BREAKER ×1 · the watch: logs silent ») ; ses cartes ne sont jamais à juger (des pannes de la watch elle-même), un compte à côté de TO JUDGE se lisait comme à comparer | le compte (avant : « ⚠ 1 card of the watch ») |
| Les cartes d'un annuaire dédié (SKY12, #1456, 02/12, sur maquette) | **une tuile à elles**, « Entra ID — dir_tenant », dans le secteur TENANT, son fil depuis son backend : les cartes d'identité d'une règle qui lit un backend dédié (TEN3, l'annuaire d'un autre tenant) ; « Entra ID — identities » ne dit que l'annuaire de la watch | la même tuile (avant : les deux annuaires mêlés, le fil depuis le workspace de la watch) ; TO JUDGE seule |
| Une carte acquittée sans verdict (SKY12, #1456, 02/12, sur maquette) | **dans le ciel jusqu'à son verdict**, en bleu (« a verdict waits ») : une seule définition de « à juger » partout — les couleurs, les lignes, le tableau, TO JUDGE ; jamais « to approve » (son Ack l'a fermé) | l'Ack la retire du ciel (avant : TO JUDGE la listait, le ciel n'en montrait rien) |
| To judge sur un grand écran (SKY14, #1815, 07/12, sur un 34" puis sur maquette) | **jusqu'à GUARDRAILS** : dans la disposition « sides », GUARDRAILS prend d'abord sa propre hauteur, To judge le reste de la colonne, l'écart gardé ; jamais sous 45 % du ciel (GUARDRAILS ouvert plus haut, To judge garde ce qu'il avait, GUARDRAILS défile ; une ligne ouverte ou fermée au clic replace les listes aussitôt, pas au rafraîchissement suivant). Mesuré avec 14 cartes : 14 vues sur un 34" et en 1 920 × 1 080 (11 et 9 avant), 12 en 1 600 × 900 (7 avant) | 45 % du ciel quoi qu'il reste dessous (avant : la liste défilait au-dessus de 450 px vides sur un 34") |
| Le texte des listes sur un grand écran (SKY15, #1846, 07/12, sur un 34" puis sur maquette) | **un facteur, ×1,5 au plus, qui suit la fenêtre** : dans la disposition « sides », le texte des quatre listes (To judge, le fil, GUARDRAILS, la légende) grandit avec la place à côté du cercle — 1 sous 440 px, puis la place ÷ 440, au plus ×1,5 ; leurs colonnes suivent le texte (440 px de leur texte, 660 px à ×1,5). La fenêtre du navigateur décide, jamais l'écran | ×1,25 ou ×1,75 ; des colonnes plus larges au texte inchangé (avant : texte de 11 px, 667 px vides entre To judge et le cercle sur un 34") ; le Ctrl + du navigateur (il rapetisse aussi le cercle et grossit l'en-tête) |
| Le texte des listes face aux noms du cercle (SKY22, #2016, 16/12, sur une capture du 34") | **jamais plus grand que le cercle** : le facteur des listes (SKY15) ne dépasse plus l'échelle du cercle (la hauteur de la boîte ÷ 920). ×1,26 sur le 34" au lieu de ×1,5, colonnes à 554 px ; rien ne change en FHD (« to judge et live feed écrits trop gros […] ça fait tache comparé aux noms dans la constellation ») | ×1,5 gardé ; un facteur plus petit, fixe |
| Un satellite qui ne sert rien (SKY22, #2016, 16/12, sur une capture) | **du côté que les lignes des autres laissent libre** : chaque tuile servie par un satellite du module compte du côté de l'arc où elle se tient. S'il y en a plus du côté du bout, il se range en tête, sinon au bout, comme avant ; les autres gardent leur ordre (« ça passe au-dessus de l'autre nœud ») | toujours au bout (SKY20) |
| Le ciel sous les listes (SKY25, #2189, 23/12, sur une capture d'Imladris en demi-écran) | **rien du ciel sous une liste** : le secteur hors d'atteinte juste après le tenant, du côté des workspaces qui le surveillent ; ses mots là où aucune liste ne passe ; le nom d'une étoile seule de l'autre côté quand il n'a pas la place du sien, coupé seulement s'il ne tient d'aucun côté, entier au survol (« le nom à rallonge […] qui passe sous live feed et live feed qui passe sur […] SEEN, OUT OF REACH ») | le nom sous la liste, entier (SKY7) ; le secteur au bout, comme avant |
| La source d'une carte du plan de contrôle (JUG8, #1977, 11/12, sur maquette) | **la ligne Who, carte repliée** : sous la tête, trois lignes courtes — Who (qui, d'où, quand), What (le statut lu, la cible), Does (rien de pris, rien de proposé) — et DETECT ONLY dans la tête ; la phrase de l'Activity Log passe en « Line », carte dépliée | Who seulement dépliée (il fallait ouvrir chaque carte pour juger) ; les trois lignes et la phrase grise gardée dessous (une carte plus haute dans To judge) |
| « C'est toi » sur une carte (JUG8 et WHO1, #1977, 11/12, sur maquette) | **par l'object id** : la watch compare l'oid de la ligne d'Azure à celui de l'opérateur (WHO1, `known`), jamais le nom ; la carte dit « operator account » en bleu, jamais en vert : un fait, pas un verdict | le nom seul, sans comparaison |
| Une adresse nouvelle (JUG8, #1977, 11/12, sur maquette) | **dans JUG8** : « new address » en ambre quand l'adresse ne paraît sur aucune carte de cet appelant des 30 jours d'avant ; le contrepoids du badge (un jeton volé ressemble à son propriétaire) | dans un lot suivant (le badge seul en attendant) |
| La ligne d'un groupe de To judge (JUG8, #1977, 11/12, sur maquette) | **elle dit l'auteur** : les auteurs et leur nombre, les adresses, « ⚠ N new address » en ambre, DETECT ONLY et la plage d'heures de ses cartes ; affichage seul, le groupe reste par règle, chaque carte garde son verdict | inchangée (déplier le groupe pour voir l'auteur) |
| Un doublon jugé seul (UND2, #2044, 16/12, sur maquette) | **deux lignes sous la tête**, carte repliée ou dépliée : source (l'adresse, ses échecs, la connexion que la corrélation a vue) et decided (quand, pour quelle adresse, son action, faite ou non, « ▸ its card », son verdict) ; « another address » en ambre quand la décision portait sur une autre | carte dépliée seulement (la source en tête de Happened, la décision dans la ligne Glorfindel : ouvrir chaque carte pour juger) |
| Plusieurs adresses sur un doublon (UND2, #2044, 16/12, sur maquette) | **une ligne qui résume** : combien, leurs échecs, les connexions vues (en rouge, nommées), pas vérifiées (en ambre, nommées), aucune (en gris, comptées) ; le détail, une adresse par ligne, la plus grave d'abord, dans Happened, carte dépliée | une ligne par adresse (au plus 3), la plus grave d'abord |
| Qui a fait l'exercice (WHO3, #2063, 17/12, sur maquette) | **une ligne window sous who**, carte repliée : le run (un lien vers sa page) et la phrase de la watch telle qu'elle l'écrit ; les badges nommés (« injector » en violet, « ⚠ not the injector » et « ⚠ not the Stratus engine » en ambre) ; « ⚠ outside any window » en ambre quand un injecteur agit sans fenêtre | tout dans le badge (le run après le badge, la phrase en infobulle : illisible au toucher) ; les badges nommés seuls (ni run ni raison, pas de « outside any window ») |
| Les cartes répétées de To judge (JUG7, #1817, 07/12, sur maquette) | **par règle** : les cartes d'une même action, d'un même type d'escalade et d'une même règle tiennent sur une ligne, le réel et les exercices à part | par règle et par adresse (deux fois plus de lignes, des groupes de deux) ; rien (avant : huit blocages d'un même brute force, huit lignes) |
| Le seuil d'un groupe (JUG7, 07/12, sur maquette) | **dès 2 cartes** ; une carte seule ne change pas | dès 3 cartes |
| Un groupe à l'ouverture (JUG7, 07/12, sur maquette) | **replié, le dépli gardé** aux rafraîchissements, en mémoire de la page | déplié ; replié à chaque rafraîchissement |
| Les mots des satellites (SKY17, #1857, 07/12, sur maquette) | **ils s'évitent** : le nom et la ligne d'un satellite prennent la première de quatre places (la leur, l'autre côté de l'anneau, dessous, dessus) où ils ne touchent rien de ce que dessine le ciel, ni les mots d'un autre satellite ; si aucune n'est libre, ils restent où ils sont | les laisser tels quels (avant : la ligne du NSG passait sous « vm-sentinel », au 34" comme en FHD) |
| Les signaux non traités dans To judge (SKY17, 07/12, sur maquette) | **« Not processed » seul** : les cartes « Signal not processed » (`cycle_failed`, sans action ni règle) tiennent sur une ligne qui dit « no rule » ; les autres cartes sans règle restent seules | toutes les cartes sans règle, groupées par action et par type (probation et drain compris) ; jamais (avant : une ligne par VM, donc 30 lignes pour 30 VM) |
| La fenêtre details et la bulle sur un grand écran (SKY17, 07/12, sur maquette) | **details à ×1,5, la bulle à ×1** : details prend le facteur des listes (SKY15) ; la bulle reste un coup d'œil qui montre tout | les deux à ×1,5, ou les deux à ×1,25 (la bulle passe alors sous la VM et défile) |
| Les cartes de la watch depuis le ciel (SKY16, #1854, 07/12) | **le libellé et le cœur** : les mots de la watch au-dessus du centre (« ⚠ the watch: logs silent ») sont un bouton qui ouvre ses cartes ; la fiche du cœur les nomme et les ouvre ; le cœur d'une tuile surveillée (Entra ID, le plan de contrôle) dit sa santé avant tout, comme le point du tableau | les mots seuls, à lire sans pouvoir les ouvrir (avant : il fallait passer par le nœud GLORFINDEL du tableau) ; une tuile surveillée verte tant qu'aucune carte ne la touche |
| GUARDRAILS sur un écran plus petit (GRD3, #1432, 01/12, sur maquette) | **compact au repos** : un garde-fou vert, ou une relaxation lue sans rien à répondre, tient sur une ligne (son nom, sa jauge et un nombre, son état) ; un clic dit ce qu'il compte et ce qu'il fait ; une ligne qui n'est plus verte reste ouverte, jamais cachée derrière un clic | chaque ligne toujours ouverte (0.7.1 : les budgets sous un défilement à 1 430 × 1 120) |
| La santé de Glorfindel (GRD2, #1365, 30/11, sur maquettes) | **au centre du ciel, E1 au repos, E′ au clic** : l'arc du module touché en pointillé dans sa couleur, une pastille orange « ⚠N » sur le cœur ; au clic, l'étiquette du module porte le défaut, sa carte s'ouvre (celle du centre pour deux modules) ; le cœur reste le battement de la watch ; un workspace muet, sur son satellite | un anneau orange (A) ; l'arc seul (B) ; un halo (C) ; une pastille seule (D) ; un bandeau |
| Un mode demandé à la watch (ACT1, #1377, 30/11, sur maquette) | **B+ : la fenêtre se ferme dès le clic** ; un toast et la tuile (« ⏳ TURNING ON », sa ligne repliée comme son menu) disent que la watch l'applique, puis un toast de résultat ; une demande non appliquée reste écrite sur la tuile, la raison du serveur et son heure, « Review & turn on ▸ » ; une seule demande à la fois par VM ; le mode d'une VM et le mode par défaut de même | A : le bouton qui attend dans la fenêtre ; B : fermer sans rien sur la tuile ; C : un toast seul, le bouton cliquable |
| La liste To judge (JUG6, 29/11) | **la même carte partout** : chaque ligne est la carte de la fenêtre, repliée — sa tête, sa question, ses réponses, « ▸ more » pour le reste ; un tap juge encore sur un téléphone | des lignes qui ouvrent la fenêtre, un tap de plus par carte |
| Les mots sous les satellites (SKY5, #1257, 27/11) | **un mélange court**, qui compte ce que comptent les blocs des modules : « 8 VMs · 4 to judge », « 13 VMs · 2 acted », « 13 kept · 1 restoring » ; jamais « rules » pour un compte de VM | « watched · governed · protected » (SKY4) |
| Les fils de la 360° face à la légende (LEG2, #1244, 26/11) | **la 360° suit la règle de LEG1** (la couleur dit l'action, le pointillé qui coule dit l'attente), dans un lot à part juste après OCT1 ; OCT1 laisse la légende telle quelle | la légende suit la 360° : le violet pour toute attente ; ou la même chose dans OCT1 |

**Choisi par défaut, sans objection :**
- `/atelier` redirige vers `/`.
- L'API de l'atelier perd son préfixe (`/api/exercises`…). L'ancien redirige jusqu'à la 1.0.
- Le cookie s'appelait encore `glorfindel_warroom` après le renommage (il est invisible) ; SEC1 l'a remplacé par `eregion_console_<port>`, une session dérivée du jeton : l'ancien n'est plus lu.
- Le service compose n'est renommé qu'en option, plus tard.
- Si Glorfindel n'est pas configuré, la console démarre sur une page qui dit quoi faire.
- Les techniques du catalogue vont dans Annatar, les pannes dans Gothmog.

## 1. Pourquoi

Le constat a été fait sur Imladris (vraies données, par le tunnel, en lecture seule) et sur une instance
locale aux données fictives, à 1440 et 1600 px. Les captures restent hors du dépôt, parce que celles
d'Imladris portent l'abonnement du banc.

- **Les deux pages parlent de Glorfindel.** `/` montre ce qu'il fait sur le trafic réel. `/atelier`
  montre ce qu'il a fait pendant les exercices : ses cycles, ses cartes, ses décisions, le verdict de
  chaque run. Le nom « Atelier » et le sous-titre « Annatar · Gothmog » nomment les outils, pas ce
  qu'on y lit.
- **Trois noms d'application et deux langues dans un seul processus.**
  - Les noms : `Glorfindel — War Room` ; `Eregion — Atelier`, présentée comme une page enfant
    (« ◂ War Room ») ; la commande `glorfindel war-room`.
  - Les langues : la page du jeton est en français, l'interface en anglais.
  - Dans Glorfindel : « War Room Incidents » et « carte MONITORING » désignent des écrans qui
    n'existent plus.
- **Onze doublons et incohérences à l'écran**, que corrige UI-1 :
  1. la même carte trois fois, et un verdict possible à deux endroits ;
  2. une carte d'exercice sans lien vers son run, et un run dont l'identifiant n'apparaît qu'une
     fois la fenêtre dépliée ;
  3. deux horloges : `16:51 UTC` d'un côté, `17:51` local sans mention de l'autre ;
  4. deux battements de la watch, en deux mots ;
  5. « read only » avec deux sens : les droits Azure, et une page qui ne lance rien ;
  6. deux comptes côte à côte, « TO JUDGE · 3 » et « 2 cards » (le rapport écarte les exercices) ;
  7. tout le rapport d'observation sur une seule ligne d'en-tête ;
  8. un filtre « 30 days » alors que les fenêtres sont vidées après 7 jours : une preuve vieille de
     10 jours s'affiche « — » ;
  9. l'identifiant de la VM affiché avec l'abonnement ;
  10. une configuration qui n'est qu'une bascule, sans adresse ;
  11. des pages servies sans `Cache-Control`, restées en cache sur Imladris (#197).
- **Un seul des cinq indicateurs de la finalité est affiché** : « isolate/block wrong », noyé dans
  l'en-tête.
- **Pas de port dédié.** Il coûterait un jeton, un tunnel et un conteneur de plus, et n'isolerait
  rien sur localhost : les cookies et SameSite ignorent le port.

## 2. Glorfindel toujours présent

- **Sans Glorfindel, les injecteurs n'ont pas de sens.** Annatar attaque sans savoir si l'attaque
  est vue, et Gothmog fait du chaos générique. C'est la finalité : « Annatar et Gothmog servent la
  confiance dans Glorfindel ; ils ne sont pas une fin. »
- **Dans un SaaS**, cela donne Glorfindel de base, avec des packs.
- **En open source**, rien ne se débloque : la règle vaut pour le produit, les profils et la
  console.

| Combinaison | Pour qui | Onglets actifs | Ce que la console dit de ce qui manque |
|---|---|---|---|
| Glorfindel | être défendu d'abord, en observation (« découvrir ») | Overview, Glorfindel, Config | « Proof: none yet » ; Annatar et Gothmog grisés, avec ce qu'ils ajouteraient |
| Glorfindel + Annatar | « ma détection marche-t-elle ? » | + Annatar | Gothmog grisé |
| Glorfindel + Gothmog | « mon infra tient-elle ? », et Glorfindel avec elle | + Gothmog | Annatar grisé |
| Tout | « défense éprouvée » (Imladris) | tous | — |

**À General.**
- Les profils de la 1.0 deviennent ces combinaisons.
- Dans D1, « chaque composant tourne seul » désigne une séparation technique (la CI, un adaptateur
  développé à part), pas un produit vendu seul.

### La vérification avant d'agir (lot Annatar et Gothmog)

**✅ Fait (V1, #214, 27/10)** : `eregion_core/watch_gate.py`, appelé par `annatar run`, chaque
run d'une campagne (et la campagne avant son premier run), `gothmog run` et `gothmog preflight` ;
tests `tests/unit/test_watch_gate.py` et `tests/unit/test_gothmog.py` ; mutants M720–M739. Le
rapport porte `metrics.without_glorfindel: true` et `metrics.detection_note` ; la console montre
« not measured, by choice » (`exercises.js`, et pour une campagne `overview.html`,
`injector.html`). Une campagne ainsi lancée le porte dans son manifeste, ne se reprend que de la
même façon et n'a pas de rapport d'analyse (M750–M759). Le canal retour fait foi s'il est
configuré, sinon le fichier local. Cibles Make d'Orodruin : `WITHOUT_GLORFINDEL=1`.

**Avant V1** : sans watch, Annatar avertissait (« no active glorfindel watch detected »), attaquait
quand même, et le run finissait en `detection: unknown`. Gothmog ne vérifiait rien.

**Depuis V1**, avant chaque run, campagnes comprises, et **avant tout appel au cloud** :
- Annatar et Gothmog lisent le battement de la watch : `watch_channel.alive(read_heartbeat())` sur
  le canal retour, ou le fichier local sur le même hôte.
- Sans battement, ils refusent, et disent depuis quand date le dernier.
- `--without-glorfindel` permet un run de développement. Le rapport l'inscrit (« detection not
  measured, by choice »), `run_report_refusal` l'accepte au tirage, et la console l'affiche à part
  de `unknown`.

**Mutants** : la vérification retirée ; la vérification placée après le premier appel ; la
dérogation absente du rapport — pour chaque injecteur (M720–M739, `docs/design/preuves.md`).

**Coût** : 1 à 1,5 jour, pour les sessions Annatar et Gothmog, avec Orodruin pour les cibles Make.

Le tirage des rapports reste dans la watch de Glorfindel, qui est toujours là.

## 3. La console

### Sections et adresses

```
/                        Overview           /?token=… once, then the cookie
/glorfindel              Glorfindel         ?card=<id> highlights that card in TO JUDGE
/dagorlad               Dagorlad (§7)      the Board; ?view=runs the Runs: ?injector=, ?run=<id>, ?campaign=<id>
/annatar, /gothmog       → 308 /dagorlad?view=runs&injector=…[&…] (until 1.0; their pages until 30/10)
/config                  Config
/runs/<run_id>           → 302 to /dagorlad?view=runs&run=…
/atelier[?…]             → 308 /[?…]
/api/exercises?injector=  /api/campaigns[/<id>]  /api/catalog?kind=  /api/channel[/detections/<id>]
                         GET only — the former /api/atelier/*, which redirects (308) until 1.0
/api/sections            GET: Glorfindel, and each injector active or greyed, and why
/api/* of Glorfindel     unchanged (state, to-judge, report, actions…)
```

### Règles

1. **Un registre de sections.** Chaque section déclare son identifiant, son libellé, son rôle (au
   survol et dans le titre), son test de disponibilité, ses routes, sa page et sa page
   d'installation. La console n'est qu'un registre, un en-tête commun et un accueil.
2. **Glorfindel est toujours actif.** S'il n'est pas encore configuré (ni `glorfindel-config.yaml`,
   ni état dans `~/.glorfindel/`, ni battement), sa page dit ce qu'il manque pour commencer.
3. **Annatar et Gothmog sont actifs** si `runs/` contient un rapport, une fenêtre ou une campagne de
   cet injecteur. Un canal des exercices configuré ne suffit pas : il ne dit pas lequel des deux
   tourne, et la page grisée le signale (« Found here »). C'est réévalué à chaque page, avec un
   cache de quelques secondes ; leurs routes ne font que lire.
4. **`--sections annatar` ou `EREGION_CONSOLE_SECTIONS`** fixe les injecteurs actifs, même sans
   données (« no run yet »). Glorfindel ne s'enlève pas.
5. **Un injecteur grisé** mène à sa page d'installation : ce qu'il ajoute, ce qu'il demande, comment
   l'ajouter, ce qui a été trouvé sur cet hôte. Dans un SaaS, cette page présenterait le pack.
6. **L'accueil** a la ligne de Glorfindel, puis une ligne par injecteur, actif ou grisé. Le bandeau
   d'observation y figure, comme sur Glorfindel : c'est la première page vue.
7. **Config** est une page : Azure, le bloc de Glorfindel (modèle, autonomie, les priorités des VM en
   lecture seule, CRT1), et les canaux si un injecteur est actif.
8. **L'en-tête commun** (`console.js`, `console.css`), le même sur toutes les pages : à gauche le
   logo et, à côté, ce qui tourne (le tag déployé, sinon la version et le commit court ; `EREGION_REF`
   et `EREGION_REVISION` passés au build par `deploy.sh`), puis les onglets (le nombre de cartes à juger sur celui de Glorfindel) ; à droite le battement de la watch,
   le canal retour si un injecteur est actif, ⚙ Config (à droite, comme dans la War Room) et
   l'horloge en UTC. Ce qui n'appartient qu'à une page reste dans la page : le point « live » du
   fil est sur la colonne LIVE FEED (Jonathan, 26/10).
9. **Les corrections du §1** :
   - le verdict seulement dans TO JUDGE ;
   - les liens carte ↔ run dans les deux sens ;
   - « read-only » réservé aux droits Azure, et les pages d'injecteurs qui disent « This page never
     launches a run » ;
   - les comptes sur l'accueil, chacun avec son sens ;
   - le filtre des fenêtres borné à 7 jours (les campagnes gardent 30 jours et « all ») ;
   - le nom de la VM, avec l'identifiant au survol ;
   - `Cache-Control: no-cache` sur les pages ;
   - la page du jeton en anglais ;
   - **le fil en direct dit le jour** (CON-D, #735) : une ligne qui n'est pas d'aujourd'hui, en
     UTC, porte « yesterday » ou sa date (`10/11 16:15:45`, l'année si ce n'est pas celle-ci) ; une
     ligne d'aujourd'hui, l'heure seule (`16:15:45 UTC`) ; la date et l'heure complètes au survol.
     Le plus récent est en haut, chaque ligne à sa place par son moment complet (`at`, en secondes,
     lu par le serveur en UTC : `_feed_when` dans `eregion_console/api.py`), jamais par l'heure
     seule ni par le texte de l'horodatage ; une ligne arrivée en retard (un signal tiré
     d'Orodruin) se range sous les plus récentes. Passé minuit UTC, les lignes de la page disent
     de nouveau leur jour. Le 11/11 au banc, un snapshot de la veille avait été pris pour celui de
     l'après-midi. Le fil d'alors, le plus ancien en haut, lisait 16:15, 21:05, 15:54, 16:22,
     18:36. Pourquoi : une **hypothèse**, que rien de ce qui reste du banc ne montre — un ordre
     juste sur deux jours, 16:15 et 21:05 la veille. Les gestes de l'opérateur
     (`manual_actions.jsonl`) restent montrés quel que soit leur âge, et un fichier de run récent
     par sa date de modification peut tenir des lignes plus anciennes. Ce qui est sûr, c'est que
     l'historique se triait sur le texte de l'horodatage et les lignes d'un tour du fil, fichier
     par fichier ; et que, quoi qu'il en soit, c'est désormais leur date qui le dit.

### Les cinq indicateurs (UI-2, #206)

Ils sont en tête de l'accueil, au-dessus des lignes des sections. Leur source est
`GET /api/indicators`, calculée par `eregion_console/indicators.py`.

**Sur 30 jours, à partir de ce que l'hôte garde** : les rapports de run (`runs/<injecteur>/<id>.json`, et ceux
des campagnes publiées), les cycles de la watch (`runs/glorfindel/*_debug.jsonl`), les cartes avec leurs
verdicts, et le catalogue. Jamais à partir des fenêtres d'exercice, vidées 7 jours après leur fin.

**La décision d'un run** est l'enregistrement de la watch pour la détection que le run a comptée :
- même technique ;
- vu à l'heure de l'attaque plus la latence mesurée par le run, à 5 secondes près.

Le rapport d'un run ne nomme pas sa VM, et sa fenêtre a disparu après une semaine. Mais cette
latence, Annatar l'a mesurée sur ce même enregistrement.

**Rien n'est inventé** : ce qui ne se mesure pas vaut `None`, et la case dit pourquoi.

**Définitions décidées par Jonathan le 27/10**, question par question :

| Indicateur | Ce qui s'affiche | En observation (`human_only`) |
|---|---|---|
| Temps pour contenir | de l'attaque à l'action vérifiée — sa relecture sur Azure, `outcome.verified_at` depuis BL1 —, médiane de ce que Glorfindel a contenu seul ; à côté, les médianes de la détection et de la décision, sur les attaques détectées ; une médiane n'est dite que si elle existe. Contenu seul mais sans temps (un T0 non retenu, une relecture sans heure) : compté, « N contained alone without a time », et sans aucune médiane « — no time counted ». Sa raison, « T0 not believed », seulement là où elle est sûre : dans Runs, tous les runs contenus seuls sans temps à T0 refusé, comptés par le serveur (`untimed_refused`, JUG12 ; un hôte d'avant garde l'ancienne règle, tous les T0 des runs détectés refusés) ; sur la ligne RESPONSE d'une campagne, qui lit les incidents, tous ceux contenus seuls sans temps à T0 refusé (sinon « each incident says why »), le compte écrit aussi sans médiane (JUG12) ; jamais sur la tuile REAL, dont le T0 est l'heure de la détection (DAG1, #2034) | « — nothing contained alone », avec la détection et la décision |
| Part contenue seule | les isolations et blocages exécutés dans le cycle, vérifiés et qui ont tenu (la définition de BL1, `analysis/containment.py`), parmi les attaques détectées ; à côté, la part **shadow** : les attaques où Glorfindel a recommandé d'isoler ou de bloquer au-dessus du seuil de confiance, sans verdict « wrong » ; le nombre de runs d'attaque de la période, ratés compris ; les pannes prises pour une attaque (une décision d'isoler ou de bloquer sur la VM d'une panne, pendant elle), en rouge | « 0 of N », et « shadow: K of N would have been » |
| Actions disruptives à tort | isolations et blocages jugés faux parmi ceux jugés, sur le trafic réel, exercices écartés (`observation_report`) ; 30 jours, les 7 jours du résumé du lundi à côté | — |
| Couverture | les techniques détectées par un run d'attaque, sur les implémentées, puis sur tout le catalogue (prévues comprises) ; les pannes à part (runs, PASS) | — |
| Âge de la dernière preuve | le plus récent run d'attaque détecté **et** dont la décision est rattachée (détection et réponse) ; vert sous 21 jours, jaune jusqu'à 30, rouge au-delà ou aucune ; au survol, chaque technique, la moins récemment prouvée d'abord | — |

**Sans injecteur**, la couverture et la dernière preuve disent qu'il n'y a rien sur 30 jours.

**Le réel sur l'accueil, les exercices dans Dagorlad** (OV1, #399, décision de Jonathan du 02/11).
Le week-end du 01/11, bree en `non_disruptive`, Glorfindel a bloqué seul cinq adresses d'un brute
force SSH, et l'accueil disait « 0 of 6 » : il ne comptait que les runs d'Annatar. Depuis OV1 :
- **TIME TO CONTAIN · REAL** et **CONTAINED ALONE · REAL** comptent le trafic réel. Un incident est
  une détection de la watch avec une décision, sur une VM qu'elle nomme, hors de tout exercice ; un
  attaquant sur une VM est un incident, ses cycles suivants sur 24 h des répétitions, jusqu'à une
  levée de son confinement ou une carte qui le dit disparu. Il
  finit comme BL1 le dit : contenu seul si une isolation ou un blocage est exécuté dans son cycle,
  relu sur Azure, et qu'il a tenu. Son T0 est l'heure de la détection, dit comme tel : aucune règle
  ne rend encore le premier événement malveillant (`docs/analysis.md`, « Le réel »). L'ombre, les
  issues (retenu, escaladé, n'a pas tenu…) et les lignes dont le réel est déduit sont à côté.
- **Actions disruptives à tort** était déjà sur le réel ; elle ne change pas.
- **Couverture** et **dernière preuve** sont des preuves d'exercice, et le disent (« · EXERCISES »).
- **Les mêmes deux indicateurs sur les exercices** — le calcul d'avant, par run, avec les pannes
  prises pour une attaque — sont en tête de la vue Runs de Dagorlad (`GET /api/dagorlad/indicators`).
- **Réel ou exercice** : la watch l'écrit dans sa ligne de debug depuis OV1 (`source`, `exercise_run`,
  ce que `_cycle_source` donnait déjà à la mémoire et aux cartes). Seul « exercise » est définitif.
  Pour le reste, c'est un exercice si l'accueil rattache la ligne à un run, si une fenêtre encore sur
  l'hôte la couvre, ou si un rapport de run la couvre sur sa VM (une panne, de son début à sa fin plus
  la grâce ; une attaque, de son T0 à la plus longue vie d'une fenêtre plus la grâce, ou sa technique
  sur toute VM si le rapport, d'avant C1, ne nomme pas la VM : large exprès, un exercice n'est jamais
  compté réel). Sinon la ligne est réelle. La tuile dit le doute dans les deux sens.

**La matrice de C1 (#80, 30/10)** a trouvé sa place dans Annatar et dans Gothmog, avec son résumé
sur l'accueil. La colonne de droite de chaque page (« COVERAGE · TECHNIQUES », « COVERAGE ·
FAULTS ») est la matrice (`GET /api/coverage?kind=…`, `eregion_console/coverage.py`) : une ligne
par entrée du catalogue, ses derniers résultats (✓ ✗ ? ·), l'âge de sa dernière preuve, son état ;
en tête, l'évolution sur douze semaines. Une ligne ouverte donne le dernier run et la dernière
preuve (date, détecté ou non, temps de détection, décision, temps pour contenir). Une technique
prouvée avant et ratée depuis est rouge (`REGRESSED`) : c'est la non-régression. Sur l'accueil,
la couverture dit les régressions (rouge, lien vers la page) et les preuves périmées ; l'âge de la
dernière preuve se lit désormais sur toute l'histoire que l'hôte garde — au-delà de 30 jours il
est dit, rouge, au lieu de « none in 30 d ». La matrice lit les rapports de run, gardés, et les
cycles de la watch ; les fenêtres ne servent qu'à confronter le T0 (SEC15) : non retenu, un run ne
donne aucun temps, et sa preuve est datée par la détection de la watch, ce que dit la tuile. Détail : `docs/glorfindel.md`, « Matrice de
couverture » ; le run au format commun : `docs/architecture.md`, « Le run, unifié ».

**« fresh », jamais « proven » (FRS1, #904, 18/11).** Un mot, un sens : « proven » est le statut
d'une entrée du catalogue, mesurée au banc (STM1g, `eregion_core.experiment`), et lui seul.
L'état d'une ligne dont la dernière preuve a moins de 21 jours est `fresh` : la valeur (`state`,
la clé du résumé), son libellé dans la matrice, sur la puce de preuve d'une carte rouge de
Dagorlad et dans `eregion coverage`. Le compteur au-dessus de la matrice dit « N fresh », puis
« M aging » à part (une preuve de 21 à 30 jours n'est pas fraîche : il les additionnait sous
« proven »). La valeur a changé avec son libellé parce que seule la console lit la matrice ;
`tests/unit/test_fresh_proven.py` le vérifie sur tous les fichiers suivis, et tombe si « proven »
revient pour la fraîcheur ou si « fresh » devient un statut du catalogue (mutants M6261–M6270).

### Les cartes (#248)

Après I1F, AL1, C2 et A3 (27/10) :
- **Chaque type de carte a un libellé** (`ESC_LABELS`) et, s'il n'est pas lié à une action, un titre
  (`_ESC_TITLES`) : `quarantine_altered`, `control_plane_change`, `identity_change`, `posture_gap`.
  Un test le vérifie contre `escalations._ESCALATION_LABELS`.
- **Une carte ancrée** (`control_plane_change`, `identity_change`, `unattributed_signal`, les
  `_ANCHORED_TYPES` du bot) porte sur une VM que la détection ne nomme pas. Elle n'a ni « 🔄 Restore »
  ni commande visant cette VM (seulement `glorfindel ack`), et la console dit « ⚓ filed on …, not about
  it » — sauf une carte du plan de contrôle ou d'identité d'avant AL1c, ci-dessous.
- **Une carte non attribuée, quel que soit son type** (ATT1, #936) : une carte qui porte
  `attribution: {state: unattributed}` (SLF1) et une action qui vise sa VM (`isolate_vm`,
  `block_suspicious_ip`, `release_isolation` : `_VM_AIMED`, l'ensemble `VM_AIMED_ACTIONS` du serveur)
  n'a pas de « ▶ Approve & execute » (`_isHeld`, `_aimsLoose`), et aucune carte non attribuée n'a
  « 📸 Snapshot » (`_isSnapshotPending`) ni « 🔄 Restore » (la route le refuse, `_restore_refusal`) ;
  son `📋 Cmd` dit « not attributed », ses candidates, renvoie
  au jugement depuis la CLI, puis `glorfindel ack`. Appelé directement, le serveur la refuse
  (`approval_refusal`). Une carte `mode_hold` d'un instantané non attribué reste approuvable pour
  l'instantané. Son titre dit le verbe, retenu (« Isolate VM — held: not attributed », `_looseTitle`), jamais le
  libellé au passé ; le « 📸 Snapshot » de la tuile reste caché tant qu'une carte non attribuée d'instantané y
  attend ; les étapes du modèle sont précédées d'une ligne qui dit qu'elles visent la VM d'ancrage (`_looseSteps`).
- **Une carte sur ce qu'elle vise** (AL1c, #597) : depuis AL1c, une carte du plan de contrôle ou
  d'identité porte sa cible (`target`, `glorfindel/card_target.py`) et n'est plus ancrée sur une VM.
  La carte dit « 🎯 about NSG nsg-… · règle … · covers vm-a, vm-b » (huit VM nommées au plus, puis
  « and N more » : `_VMS_SHOWN`, comme Discord), puis ce que la ligne n'a pas pu dire
  (« limit: … »). Une carte sur un NSG est sur la tuile du NSG **et** sur chaque VM qu'il
  couvre, la même carte (un Ack) ; sur un groupe ou sur le plan de contrôle, sa propre tuile
  (`GROUP`, `CONTROL PLANE`, `_TILE_BADGES`) ; une carte d'identité, sur la tuile « Entra ID —
  identities » (`IDENTITIES`), jamais celle d'une VM. Ces tuiles à part portent un nom avec « : »,
  qu'aucun nom de VM ne contient (`_ownTile` : `entra:identities`, `group:<id>`, `plane:control`) :
  jamais une tuile partagée avec une VM nommée `control-plane` ou comme le groupe, et leurs cartes
  sur elles seules. TO JUDGE nomme la cible (« 🎯 NSG … »,
  « 🎯 Application … »), le verdict par le même chemin. Aucune de ces tuiles ne compte parmi les VM
  « unprotected » de RECOVER. Une carte d'avant AL1c, sans cible, garde son « ⚓ » et dit « filed on
  …, may not be about it » (`_FILED_BEFORE`, TO JUDGE de même) : rangée sur la première VM en ligne,
  ou sur la VM elle-même (un rôle sur la VM), elle ne peut dire laquelle.
- **Détection seule** (AL1, C2) : la décision vient du code, sans action ni confiance. La carte et
  TO JUDGE donnent son titre, sa règle et sa sévérité (`critical` en rouge) ; le fil dit « escalate →
  control plane » (`held_by` de la ligne de debug).
- **TO JUDGE laisse de côté** les cartes qui ne sont pas des décisions, comme Glorfindel
  (`escalations._NOT_DECISIONS`, quarantaine modifiée comprise).
- **La ligne « Drill »** (DRL1b, #613, « Weekly drill » jusqu'à DRL2c, #1911 ; `docs/design/drill-banc.md`
  §4.2, §13, `docs/design/drill-rythme.md` §10) : sur la page de Dagorlad, entre le tableau et les drills,
  le drill tel que la watch l'a jugé (`GET /api/dagorlad/drill`, lecture seule) — le rythme suivi (« tue,fri
  19:00 UTC (armed) », celui du permis ; « (the drill file's) » sans rythme armé), la dernière occurrence, son état (`proof`, `missed`,
  `not_run`, `rearm_expected`… ; « @ » quand le bot a mentionné le rôle), pourquoi, la prochaine,
  « next allowed after … » quand un réarmement met le prochain créneau à moins de 23 h 30 du dernier
  créneau joué (`MIN_GAP_S` + `WINDOW_S`, une borne prudente tirée de l'heure planifiée),
  l'armement tel qu'Imladris le lit, les occurrences d'avant (« before: » ; sous `rearm_expected`, dit dès
  le désaccord, celle du créneau en cours y figure, DRL2d ; un `missed` de ce créneau met la puce en
  rouge, DRL2f), et pour un autre rythme les commandes à
  copier dans un terminal (`make orodruin-drill-check DRILL=… TARGETS=VM_NAME DAYS=… AT=…`, puis
  l'apply de la Logic App, `make orodruin-plan` puis `make orodruin-lock`, `drill_autostart_at` posé
  comme le check le dit, puis `make orodruin-drill-arm` aux mêmes arguments, `commands` de la
  réponse, DRL2f) ; au même rythme, le check puis l'armement (`rearm`), montrés sous
  `rearm_expected` seulement (sous une preuve, rien n'attend de réarmement), le check disant si l'apply
  vient d'abord (la page ne connaît pas les jours de la Logic App, qui peuvent ne pas être ceux du
  permis : « apply first », DRL2g) : la page ne les lance pas,
  n'a aucun bouton qui arme et aucune route qui écrit. La tuile LAST PROOF de l'accueil dit
  « from the drill <nom> » quand la dernière preuve vient d'une occurrence du drill, avec la
  technique la moins récemment prouvée à côté (le biais du §1.1). Tout échappé, aucun script en ligne.
- **Un verdict proposé sur la carte d'exercice attendue** (VP1, #615 ; `docs/design/drill-banc.md`
  §8.2) : la carte qui est la détection que le drill de la semaine attend — sa règle, sur sa cible,
  dans le délai de son attente après le T0 et dans la fenêtre, la première du fil — porte, sous son
  « ⚑ exercise », une ligne « ⚖ proposed: right — the detection the drill … expected (rule …, its
  target, N s after T0 ≤ M s); the decision stays yours », avec **✓ Confirm right** et **✗ Refuse**
  (dans la ligne et dans la carte ouverte). Confirmer en fait le verdict de l'opérateur
  (`POST /api/escalations/<id>/proposed/confirm`, `escalations.confirm_proposed` : `verdict_from:
  proposed`), et acquitte la carte comme tout verdict ; refuser l'efface, et il n'est jamais reproposé
  (`…/proposed/refuse`) : la carte reste à juger. Une carte d'exercice sans proposition dit pourquoi,
  en gris (« ⚖ no proposed verdict: … »). Un verdict proposé n'est jamais un verdict : la carte reste
  dans TO JUDGE et dans son compte, le rapport et les indicateurs ne le comptent pas. Il ne compare que
  la détection : la décision reste à juger. Aucune autre carte n'en montre (`to_judge` ne le porte que
  sur une carte d'exercice). Textes échappés (`_attr`), actions dans `ACTIONS` (`confirmProposed`,
  `refuseProposed` et leurs variantes de la carte ouverte).
- **Le titre d’une carte de la watch** (WTH1b, #1424) vient de `escalations.WATCH_TITLES`, que lit aussi
  le bot Discord. `/api/state` et `/api/to-judge` ajoutent `title` aux cartes des types du catalogue. La
  console échappe ce titre à l’affichage et se replie sur le libellé du type si le champ manque.
- **Une carte sans fuseau reste dans TO JUDGE** (VP1c, #920 ; `docs/observation.md`) : `/api/to-judge`
  la garde quelle que soit la période, en tête, `time_unreadable: true` ; la ligne dit « ⚠ time
  unreadable — judge it all the same » (`_UNTIMED` en titre) et ne la date pas. Tout âge que la page
  calcule (`_relTime`) refuse une heure sans fuseau ou illisible (« time unreadable ») : un navigateur
  la prendrait pour son heure locale.
- **Une ligne de TO JUDGE ouvre sa carte** (JUG1, #760 ; au banc du 12/11, elle ne s'ouvrait pas) :
  `openJudgeCard` montre la carte telle que TO JUDGE la porte (`/api/to-judge` : ses étapes, et ce
  qu'a fait une action prise seule), complétée par la carte en attente de `/api/state` quand elle y
  est — son contexte, ce qu'elle vise, sa raison, l'explication du modèle, ses étapes —, une note et
  ses trois verdicts : c'est toujours TO JUDGE qui juge. La note, les boutons de la ligne et le lien
  du run gardent leur clic (`stop`).
- **Une tuile qui replie plusieurs cartes les montre toutes** (JUG1 ; au banc du 12/11, les six cartes
  d'un NSG, « ×6 », n'en montraient qu'une) : dans ses détails, chaque carte du groupe a son titre,
  son heure, son id, son contexte, sa raison, son explication et son chemin vers le verdict
  (« to judge ▸ », qui ouvre la carte, ou « judged: … »), son plan (celui d'une carte d'identité, avec
  son « Verify », IR1a) ou ses étapes, et sa requête proposée — `_cardDetail`, le même corps que la
  carte ouverte depuis TO JUDGE (`_cardBody`). L'Ack du groupe acquitte toujours les cartes du groupe ;
  une carte « exécutée » n'est jamais groupée avec une carte d'un autre type (`_groupEscs`).
- **La carte « exécutée »** (JUG1, `autonomous_action`) : une action disruptive prise seule et
  vérifiée, « VM isolated from network — done alone, to judge », avec « ✓ done alone · mode … » et la
  vérification, puis les preuves de la ligne ; ni Approve ni bouton qui défasse (son type n'est pas
  dans `_HELD_TYPES`) ; sa commande donne le verdict, puis le chemin habituel qui la défait.
- **Une tuile NSG** pour une carte dont la ressource est un NSG ; seul PROTECT la relie, et elle ne
  compte pas parmi les VM « unprotected » de RECOVER.
- **`/api/state` donne `handled`** : les cartes résolues avec une note dans les dernières 24 h. Une carte
  qu'un humain acquitte n'a pas de note et n'y figure pas. Limite : une carte que Glorfindel ferme parce
  que la règle n'est plus orpheline (souvent un humain qui a lancé la commande de la carte) y figure aussi ;
  la note dit laquelle.
- **Le détail d'une carte échappe tout ce qui vient d'Azure ou du modèle** (raison, étapes, requête
  proposée) : un nom d'application Entra ID ou de règle NSG choisi par un attaquant ne s'exécute pas dans la page.

**Le plan d'une carte d'identité, et Verify (IR1a, #552, 05/11)** :
- Dans le détail d'une carte `identity_change` qui porte un plan (`identity_plan`, écrit par la watch,
  `docs/glorfindel.md`), la console montre le plan à la place des étapes : « Verbs (the identity
  executor's, IR1c) » puis « Steps for a human », chacun avec sa commande complète, ce qui n'a pas été
  lu (« not read: … », jamais inventé), la commande qui le trouve, ce qu'il faut garder avant, l'effet
  de bord et le retour arrière. Un bandeau dit quand Graph n'a pas été lu, et pourquoi. Aucun
  exécuteur avant IR1c : chaque ligne se fait à la main, avec le compte de l'opérateur.
- **🔎 Verify** (`verifyIdentity`, `POST /api/identity/verify/<id>`) écrit la demande sur la carte, pour
  la watch. **La console ne lit jamais Graph** : elle n'a aucun droit sur Entra ID. La watch relit
  Graph (~10 s) et note le résultat au fil de la carte (`identity_checks`) ; la page relit l'état
  toutes les 5 s pendant une minute, puis dit que la watch n'a pas répondu (la demande reste sur la
  carte). Les trois derniers résultats sont montrés : **held** (vert), **NOT held** (rouge),
  **unreadable (never « held »)** (jaune), chaque étape dite. Le bouton n'écrit rien sur Azure : le mode
  lecture seule le laisse actif.
- **Ce que Verify lit, et ce que veut dire sa réponse (VRF1, #1894, 08/12)** : le bouton a sa bulle, comme
  celui de la levée (« The watch reads Entra again (read only): is the plan below applied? Nothing changed,
  nothing judged — the verdict stays with the card's answers », `_VERIFY_TIP`). Sous chaque réponse, et
  dans son toast, une ligne de sens (`_checkMeaning`) : held, le plan est appliqué ; NOT held, pas encore
  — attendu si l'identité est légitime et gardée ; unreadable, impossible à dire. Un « unreadable » faute
  de lecteur du tenant de la carte (les mots de la watch, `graph.reader_for` et `dir_reader.reader`,
  reconnus par `_NO_READER`, une constante de la console) le dit en clair, avant les variables que nomme
  sa raison ; la ligne suit le verdict de la carte, jamais la raison d'une de ses étapes : un NOT held
  dont une étape non comptée (les sessions de l'auteur) n'a pas de lecteur reste NOT held (SKY21). Le
  toast reste 10 s (6 s avant VRF1), le temps de lire la ligne. Rien ne change dans `entra_check.py`.
  Tests : `tests/unit/test_console_identity_verify.py` (le vrai `_identityPlan` et le vrai
  `verifyIdentity`, sur des cartes et des réponses de la watch, son lecteur choisi par le tenant de la
  carte) ; mutants M6032–M6035, et M6119 (`scripts/mutants/SKY21.py`).
- Tout champ du plan est un texte du dehors (un nom d'application choisi par un attaquant) : écrit par
  `_attr`, toujours (`tests/unit/test_console_escaping.py`, mutant M3898). Le bot montre le plan (les
  étapes de la carte), il n'agit pas (§3.2, Q5) ; la console a, depuis IR1ce, le bouton d'un verbe
  d'identité (ci-dessous), jamais d'une étape de l'humain.
- Tests : `tests/unit/test_console_identity_plan.py` ; mutants M3880–M3899 (`scripts/mutants/IR1a.py`).

**Le bouton d'un verbe d'identité (IR1ce, #1652, 05/12 ; `docs/design/reponse-identite.md` §9.14)** :
- Derrière `EREGION_IDENTITY_QUEUE=1`, sous les verbes du plan, « Identity queue — the console deposits,
  identity executes » : chaque proposition signée par la watch (`identity_proposals`), son verbe, le
  principal (son nom, les 8 premiers caractères de son object id, l'id entier au survol), son poids, et
  **Ask entra_disable_principal** (`askIdentity`, `POST /api/identity/request/<carte>`). Le clic dépose
  une demande signée par la clé de la console pour `identity` ; la console ne signe aucune approbation et
  n'agit sur rien. Pour un verbe lourd, la réponse et la carte donnent la commande du poste,
  `make identity-act REQUEST=<id>`.
- Chaque demande de la carte dit son état (`asked`, `received`, `done`, `refused`, `failed`,
  `not_taken`), le code et la raison du reçu d'`identity`, tels quels (`_attr`). Depuis IR1cn, un reçu
  nomme la carte et le verbe de sa demande une fois celle-ci vérifiée (ci-dessous) : la console le rattache à
  cette carte seule. Un reçu qui n'en nomme aucun — `received` écrit d'abord par `judge`, avant la
  vérification ; `failed`/`interrupted` d'une demande coupée avant d'être vérifiée (`recover`, à son démarrage
  suivant) ; ou un reçu laissé par un `identity` d'avant IR1cn — se rattache à sa demande par l'id de la
  demande (signé dans le reçu, aléatoire, unique), et le verbe compté est celui de la demande (constat 1 de la
  relecture r3) ; un reçu qui nomme une autre carte ne s'y rattache jamais. La console compte comme
  l'exécutant (constat A de la relecture r2) :
  **tous les boutons de la carte disparaissent tant qu'une demande de la carte attend**, quelles que soient
  sa proposition et son verbe (`waits`) ; l'aller disparaît sur toutes les propositions dès qu'un aller est
  **pris** sur la carte — fait, ou échoué une fois pris (`failed` de code `write_failed` ou `interrupted`,
  `TAKEN_FAILED`) —, la carte dit « … taken on this card — one verb per card ». Après l'aller fait,
  **↩ Ask entra_enable_principal**, le retour, vient. Un refus d'`identity` d'avant la prise (débit,
  interrupteur, registre illisible) ou un échec pendant le jugement ne prend rien : le bouton revient. Un
  refus de la console (une demande de la carte qui attend, un verbe déjà pris sur la carte, quelle que soit
  sa proposition : un par carte, décision du 04/12 ; un retour sans reçu lu de son aller fait) est dit en
  toast, la raison du serveur telle quelle. Le débit du tenant (un verbe par heure) se lit dans le reçu, sur
  la carte. **Où la console diffère encore** :
  - Elle compte d'après les reçus. L'exécutant garde un reçu `done` 30 jours, autant que son registre garde
    le verbe pris (`DONE_KEEP_S`, tiré de `KEEP_DAYS` : une seule constante ; IR1cq, #1827, tranché A par
    Jonathan le 07/12, Q6), sa demande balayée depuis longtemps ; la console lit pour cela autant de reçus que
    la watch, les plus récents d'abord (`identity_receipts.READ_MAX`, 2000 ; 256 avant IR1cq). Tout autre reçu
    (`refused`, `failed`, `received`) part deux heures après sa dernière écriture, une fois sa demande partie
    (`RECEIPT_KEEP_S` ; la demande est balayée au bout d'une heure). **Le retour n'est offert que tant
    qu'`identity` relit la preuve de la proposition** (relecture r1 d'IR1cq, constat 1) : l'exécutant relit,
    pour le retour comme pour l'aller, la ligne du journal que nomme la proposition, sur
    `identity_queue.EVIDENCE_DAYS` jours (3, le `timespan` de `identity_evidence.py`, la même constante) ; au-delà
    il refuserait `evidence_mismatch`, critique, et ouvrirait une carte « queue_tampered » fausse. La console
    borne donc l'offre à l'heure de cette ligne plus 3 jours, moins une heure de marge (`EVIDENCE_MARGIN_S` : la
    vie d'une demande, 15 min, puis la lecture d'`identity` ; les horloges). L'heure de la ligne est celle que
    la carte porte (`identity_plan.event_at`, le `TimeGenerated` que compte la fenêtre de l'espace de travail :
    la plus juste), sans jamais passer l'`issued_at` signé de la proposition (la ligne le précède ; un champ de
    la carte plus tard ne rallonge pas l'offre) ; illisible, l'`issued_at` moins la fenêtre de la règle (une
    heure, `EVIDENCE_LEAD_S`). Passé cette borne, la carte dit à la place du bouton « the evidence is no longer
    read by identity (its line older than 3 days, less 60 minutes): enabling the principal again is a human's
    gesture, by hand in the test tenant », et le serveur refuse la demande avec la même raison. De même quand le
    reçu `done` ne dit pas `held: true` (le registre refuserait `nothing_to_undo`, `undone_by_me`) : « Graph
    never said the principal disabled after identity's verb: a human checks it and enables it again by hand in
    the test tenant » (constat 2). Ne plus relire la preuve au retour, ou élargir son `timespan`, sont des
    décisions de sûreté qui ne sont pas prises. Le reçu parti (30 jours),
    **ni l'aller ni le retour ne sont plus offerts d'ici pour ce qui est fait** : la carte (sa proposition vit
    24 h) rend l'aller, et ce clic ne mène qu'à un refus d'`identity` (`card_rate` ou `proposal_consumed`),
    son reçu dit sur la carte ; le retour n'est plus offert, et demandé, la console le refuse : « no receipt
    of identity read saying entra_disable_principal done on this card: the way back is not asked from here —
    if identity disabled the principal (its receipt done goes 30 days after its writing, as its register
    forgets the verb; any other, two hours after, once its request is gone), a human checks it and enables it
    again by hand in the test tenant ». La même raison vaut quand un reçu de l'aller se lit sans dire `done`
    (`refused`, `failed`) : elle ne dit pas le reçu parti (constat 1 de la relecture r4). Le retour est alors
    un geste humain (aucune commande du poste ne le dépose : `make
    identity-act` signe l'approbation d'un aller lourd, jamais un retour).
  - `recover` écrit `interrupted` pour tout reçu resté `received`, même quand la coupure est arrivée avant
    `claim` (« cut by a stop of identity while judged ») : l'exécutant n'a alors rien pris et jugerait un
    nouveau clic. La console, qui ne peut pas trancher sur le reçu, le compte pris — la plus stricte : le
    bouton reste caché jusqu'à ce que le reçu parte (`RECEIPT_KEEP_S` : 2 h après le redémarrage d'`identity`,
    qui l'écrit, une fois la demande partie ; un reçu sans carte, coupé avant la vérification, ne le cache que
    tant que sa demande est là, ci-dessous), et le reçu demande de vérifier le principal à la main (constat 3
    de la relecture r4).
  - Une demande balayée avant le redémarrage d'`identity` laisse, depuis IR1cn, un `interrupted` qui nomme
    sa carte : la carte le dit et compte l'aller pris. Ne se rattache à rien un reçu sans carte (coupé avant
    la vérification, ou d'un `identity` d'avant IR1cn) dont la demande est partie : la carte ne le dit pas, et
    rend le bouton ; le clic est jugé par `identity` (son registre, `claim` sous verrou).
  - Un `received` resté après la vie de la demande (`identity` coupée pendant le jugement, pas encore
    redémarrée) se montre, mais ne tient plus la carte ; un clic ne mène, là encore, qu'au refus
    d'`identity` (son registre, `claim` sous verrou).
- Sans `EREGION_IDENTITY_KEY`, la carte dit qu'elle ne lit pas les reçus ; l'interrupteur éteint, qu'aucun
  verbe ne se demande d'ici.
- **Dans un déploiement en lecture seule** (`GLORFINDEL_READ_ONLY`, lu comme le lit le connecteur et le
  bandeau ; IR1cp, #1825) : **le bouton est grisé**, l'aller comme le retour, « read-only deployment: nothing is
  executed » au survol, et la file le dit au-dessus des boutons, sans survol ni clic (« Identity queue —
  read-only deployment: nothing is executed: no verb asked from here ») ; le bouton grisé ne nomme aucune
  action. **Le serveur refuse aussi la demande**, avant de lire la carte et avant tout dépôt, et dit sa raison
  (« read-only deployment: nothing is executed — no verb of identity is asked from here »). Tranché A par
  Jonathan le 07/12 (Q4) : sous « nothing is executed », aucun clic ne mène à une écriture dans Entra ID. Avant,
  IR1ce laissait le bouton actif (la console n'écrit rien sur Azure, `identity` a ses propres droits, derrière son
  propre interrupteur). Hors lecture seule, rien ne change. 🔎 Verify reste actif : il n'écrit que sur la carte.
  Tests : `tests/unit/test_console_identity_requests.py` (`-k read_only`) ; mutants M2525–M2528
  (`scripts/mutants/IR1cp.py`).
- Une carte acquittée, fermée ou remplacée ne laisse aucune demande (à l'Ack, à chaque lecture de
  `/api/state`, toutes les 10 s).
- Tests : `tests/unit/test_console_identity_requests.py` (les reçus `received` et `interrupted` produits
  par l'exécutant lui-même, le `World` de `tests/unit/test_identity_executor.py` : avec leur carte, sans
  carte, ou laissés par un `identity` d'avant IR1cn) ; mutants M9907–M9914, M9947–M9950, M9983–M9984,
  M9999, M9970, M9865–M9866 (`scripts/mutants/IR1ce.py`).

**Ce que portent les reçus d'`identity` (IR1cn, #1666, 05/12)** : l'exécutant d'identité signe un reçu par
demande dans `runs/identity/<service>-<id>.json` (`eregion_core/identity_receipts.py`), que la console lit sans
l'écrire. Chacun dit la carte, le verbe et la cible de sa demande une fois celle-ci vérifiée : `received`
(réécrit après la vérification), `refused`, `done`, `failed`, et `interrupted` (au redémarrage, lu dans le
registre d'`identity` ou dans le reçu `received`, même quand la demande est partie ; jamais la carte d'un
autre jugement du même id : l'entrée du registre n'est prise que du même service et de la même heure). Un reçu
reste sans carte quand la demande est refusée ou coupée avant d'être vérifiée, ou quand un `identity` d'avant
IR1cn l'a laissé (encore là jusqu'à 2 h après un déploiement, `RECEIPT_KEEP_S` ; un `done`, 30 jours depuis IR1cq) : la console le rattache alors
par l'id de sa demande. Un reçu qui nomme sa carte n'est dit que sur elle, sa demande partie ou non ; un
`interrupted` écrit après le balayage de sa demande y compte l'aller pris (tests :
`tests/unit/test_console_identity_requests.py`). Détail : `docs/design/reponse-identite.md`, §9.14.

**La levée après un restore et la probation (LEV5, #1655, 05/12)** — `eregion_console/lift_view.py`,
`eregion_console/static/lift_card.js` (chargé avant `glorfindel.js`) ; la règle : `docs/design/levee-probation.md`.
- **La tuile** d'une VM isolée porte la puce de sa porte (⚿ `door open`, `door unreadable`, `door closed`),
  telle que le serveur l'a lue (`/api/state`, `lift`), et `HELD` quand une retenue la tient ; à côté, « Keep in
  quarantine » (une garde seulement : la watch ne lève jamais seule la VM ; la levée d'un humain passe avec un
  avertissement, la retenue reste) ou « Release hold » (le nom de la VM tapé). Une VM en probation, même levée,
  garde son entrée dans `/api/state` : « PROBATION · until <fin> » et ce qui la suspend ou la finit (un état
  `probation`). Limite : une VM seulement en probation (levée, plus isolée ni bloquée) n'est pas dessinée sur
  le ciel.
- **Les cartes** de la levée (`release_hold`, `lift_signal_after_restore`, `lift_human`, `lift_door_open`,
  `lift_reinfection`, `lift_ports_open`) et `probation_started` (information) ont leurs libellés ; une carte de
  la levée dit la porte lue et porte « Lift into probation » ; une carte `lift_door_open` porte aussi
  **🔎 Verify** (`POST /api/lift/verify/<id>`) : la watch relit la porte par le même calcul (sa passe des
  restores, aussitôt, une fois par demande) et note sa lecture sur la carte ; la page relit l'état pendant
  une minute, puis dit que rien n'est venu. Verify ne lève rien : la lecture seule le laisse actif.
- **La confirmation liée à la porte** (Codex 9) : Release, Reset et « Lift into probation » passent par
  `liftAsk`, qui lit `GET /api/lift/<vm>` ; une porte `open` ou `unreadable` demande de taper l'état lu, et
  la levée le rapporte (`?door=`) ; le serveur refuse une levée qui ne le porte pas (`door_refused`, sa raison
  dite). Par la file (FS1), la demande signée porte cet état (`door`) et la watch relit la porte au geste : un
  état qui n'est plus le bon revient refusé dans le reçu ; relu au geste autrement que la porte du serveur
  (confirmée ou non : la page n'envoie aucune porte sur `closed` ni `not_read`), le refus dit l'issue (LEV5b :
  l'état relu confirmé par la CLI ; la configuration illisible, sa réparation ; Verify seulement sur une carte
  `lift_door_open`), la confirmation rouverte redonnant la lecture de la watch. Une porte `not_read` se dit par `lift_door.NOT_READ_SAID` (quand la watch la lit). Une VM retenue avant la porte (cas 1 à 3) montre la porte que la watch a lue au-delà de la retenue (LEV5c, Q5 du 07/12) : `open` ou `unreadable`, la confirmation est demandée comme ailleurs, la retenue reste ; la page n'a pas changé, elle dit l'état du serveur. `/api/state` lit les reprises et les cartes en attente
  une fois par relève, pour toutes les portes. `lift_human` y est dit en lecture seule, avec ce qui manque (aucune opération de la configuration).
- Les boutons d'écriture (`liftAsk`, `confirmKeepInQuarantine`, `confirmReleaseHold`) sont dans
  `_WRITE_HANDLERS` ; tout texte du dehors passe par `_attr`, aucun script en ligne (`_on`, `ACTIONS`).
- Tests : `tests/unit/test_lift_view.py` (les fonctions de la page exécutées), `tests/unit/test_lift_door.py`,
  `tests/unit/test_lift_door_queue.py` ; mutants M9927–M9940, M9963–M9968, M9971–M9972 (`scripts/mutants/LEV5.py`).

**Mutants M570–M575** (`tests/unit/test_console.py`) :
- M570 : un type sans libellé.
- M571 : une carte du plan de contrôle retrouve Restore.
- M572 : la quarantaine modifiée demande un verdict.
- M573 : le fil perd `held_by`.
- M574 : une résolution reste sur la tuile au-delà de 24 h.
- M575 : un acquittement passe pour un geste de Glorfindel.

### La carte de l'infra au scroll (TOPO1, #927, 19/11)

La carte de l'infra se redessine toutes les 5 s. Avec beaucoup de cartes, elle sautait au scroll.
Les causes ont été mesurées dans Chromium sans tête, sur le jeu d'exemple augmenté de 30 VM :
- **Les fils se décalaient.** Le svg défile avec les cartes, mais les points étaient pris dans le
  repère de l'écran. Chaque rafraîchissement pendant un scroll posait les fils 400 px trop haut,
  la distance défilée.
- **Le scroll était coupé.** Le conteneur de scroll était lui-même remplacé, puis sa position
  remise à la main.
- **Le redimensionnement n'était pas suivi.** Après un redimensionnement, 11 fils sur 34 tombaient
  à côté de leur carte.

Les règles, dans `glorfindel.js` :
- `#topo-graph` (le conteneur de scroll), `#topo-svg` (les fils) et `#topo-body` restent d'un
  rendu à l'autre. Seul le contenu de `#topo-body` est remplacé ; `#topo-body` n'a pas de boîte
  à lui (`display: contents`). La coquille n'est reconstruite que s'il manque l'un des trois
  (TOPO1b : avant, un `#topo-body` absent levait une erreur).
- Un point se prend dans le repère du contenu : sa position à l'écran, plus `scrollTop` et
  `scrollLeft`.
- Un `ResizeObserver` sur la carte et sa rangée de cartes redessine les fils, au plus une fois par
  image, et seulement quand une taille a changé. Chaque rendu observe sa nouvelle rangée, et une
  observation commence par une notification : sans ce contrôle, chaque rafraîchissement dessinait
  les fils deux fois (TOPO1b, mesuré : 4 tracés pour 2 rafraîchissements, puis 2). Sans
  `ResizeObserver`, les fils se dessinent à chaque rendu, pas au redimensionnement.

Mesuré après le correctif : un écart sous le pixel, la carte défilée ou non, et le même conteneur
après le rafraîchissement. Après un redimensionnement, les 34 fils tombent sur leur carte. Un
rendu de 34 cartes coûte 4 ms : le remplacement du contenu ne fait pas sauter le scroll.
Tests : `tests/unit/test_console_topology.py` ; mutants M6386–M6390 (`scripts/mutants/TOPO1.py`).

> **Retiré par OCT1** (#1240, 26/11) : les fils, leur svg, leurs points et leur `ResizeObserver`. Reste le conteneur qui survit au rafraîchissement, pour le tableau et la 360° ; M6387, M6390 et M6509 le mesurent.

### Les adresses d'une VM sur sa carte (IPS1, #931, 19/11)

Une alerte nomme une adresse (une ligne de flux, une requête KQL) : il faut retrouver sa VM, et
savoir si Internet peut la joindre. Avant IPS1, la seule IP d'une carte était celle d'un attaquant
bloqué. Jonathan a choisi l'option A sur une maquette (ligne « Les adresses d'une VM » des
décisions, plus haut).

**Ce que la carte montre.**
- **Repliée comme dépliée**, une ligne sous la rangée du mode : les IP privées (quatre au plus,
  puis « +N »), puis l'IP publique derrière 🌐, en jaune. Ctrl+F retrouve donc la VM d'une
  adresse sans déplier, jusqu'à quatre adresses ; au-delà, il faut déplier la carte.
- **Dépliée**, sous la ligne du NSG, le détail par carte réseau (`⇄ <nic>`) et l'âge de la
  lecture (« read by the NSG audit … », le `timestamp` de l'audit de la VM).
- **Une adresse se copie d'un clic** (`copyAddr`). Le bouton prend le clic, la carte ne se déplie
  pas. Dans un contexte sûr (la boucle locale, le tunnel SSH), la page écrit le presse-papiers.
  Ailleurs (une adresse http du tailnet), il n'y a pas de presse-papiers pour la page : le
  navigateur copie l'adresse sélectionnée pendant le clic même (`execCommand('copy')`), car une
  sélection laissée pour Ctrl+C partirait au rafraîchissement suivant. L'adresse doit être
  sélectionnable : une carte `draggable` reçoit `user-select: none` de Chromium, d'où
  `user-select: text` sur `.vm-ip`. Le toast dit ce qui s'est passé, « copied » ou « not copied »,
  d'après la réponse du navigateur, jamais une copie qui n'a pas eu lieu. La première relecture
  a mesuré le défaut (l'adresse annoncée « selected », rien de sélectionné).
- **Ce qui ne s'est pas lu est dit.** Un audit NSG en échec donne « ip — », sa raison au survol,
  et en entier sur la carte dépliée. Une IP publique dont l'adresse ne s'est pas lue donne
  « 🌐 ? » (la raison au survol) : la VM reste montrée exposée.
- **Deux sortes d'IP sur une carte.** Les adresses de la VM sont du texte simple ; l'adresse
  publique est en jaune, jamais un badge plein. Le badge orange plein reste l'adresse d'un
  attaquant bloqué (« BLOCKED »).

**D'où viennent les adresses.** De l'audit NSG (`check_nsg_access`, chaque entrée de `nsgs[]`) :
`ips` (déjà là) et `public_ips` (IPS1a : `{address}`, ou `{address: null, error}`). La page les
relit avec l'audit, toutes les 5 min : une adresse dynamique peut avoir changé depuis, et l'âge
de la lecture le dit. Tout ce qui vient d'Azure passe par `_attr`. Le bot Discord n'est pas touché.

**Une VM sans NSG (IPS2, #950, 19/11).** Une VM sans NSG ni sur sa carte réseau ni sur son
sous-réseau faisait échouer l'audit avant la lecture de ses cartes réseau : sa carte disait
« ip — », alors que c'est la plus exposée. Jonathan a choisi, sur une maquette, de montrer ses
adresses et de dire que rien ne la filtre (écarté : les adresses seules, sans signal).
- IPS2a garde le check « NSG access » en `fail`, mais lui fait porter `data.nsgs[]` : une carte
  réseau sans NSG y est à `nsg_scope: "none"`.
- La carte montre ses adresses, une puce « NO NSG » dans la rangée du mode (au survol : les cartes
  réseau sans NSG, « nothing filters its traffic »), et l'IP publique d'une carte réseau sans NSG
  en rouge (au survol : « nothing filters <adresse> »). Le rouge se pose carte réseau par carte
  réseau : l'IP publique d'une autre carte, filtrée, reste jaune.
- Un check en échec n'est jamais lu comme réussi : la coche reste ✗, la carte dépliée dit « NSG
  audit failed: … », et ni la ligne du NSG ni l'inventaire de repli de PROTECT ne lisent un check
  en échec (sans cela, « 2 NSGs across NICs » pour une VM qui n'en a aucun).

**La raison en anglais (IPS2).** Un élément de `public_ips` en échec porte un `code`
(`forbidden`, `not_found`, `not_allocated`, `unreadable`) à côté de ses mots, en français, en
texte libre. La page affiche un libellé anglais par code (« access denied (Reader missing on its
resource group?) »…), et les mots d'origine au survol. Un code qu'elle ne connaît pas, ou une clé
du prototype (`constructor`), donne les mots tels quels : la table ne se lit que par ses propres
clés. Écarté : garder le français.

Mesuré dans Chromium sans tête, sur la console du jeu d'exemple avec un audit simulé au contrat
d'IPS2a : une VM sans aucun NSG, une VM dont une carte réseau sur deux n'en a pas (le rouge sur la
seule IP publique de celle-là), les quatre codes de raison, et un code inconnu dit tel quel, une valeur piégée écrite en texte.
Tests : `tests/unit/test_console_no_nsg.py` ; mutants M6521–M6530 (`scripts/mutants/IPS2b.py`).

**Mesuré** dans Chromium sans tête sur la console du jeu d'exemple, avec un audit simulé par des
adresses de documentation (RFC 5737) et une valeur piégée : les quatre cas (IP publique, multi-NIC
avec « +1 », audit en échec, IP publique illisible) ; la copie (le presse-papiers tient l'adresse,
la carte reste repliée) ; la valeur piégée écrite en texte, aucun élément créé. Hors contexte
sûr (la console servie sous `http://console.test`, `isSecureContext` faux, pas de
`navigator.clipboard`) : un vrai clic copie l'adresse ; une copie refusée (`execCommand` rend
`false`) ou une adresse non sélectionnable dit « not copied ». Aucune capture de
la doc ne montre la page Glorfindel : le jeu d'exemple n'a pas d'adresses à porter.
Tests : `tests/unit/test_console_ips.py` ; mutants M6431–M6442 (`scripts/mutants/IPS1b.py`).

### La bande d'un audit illisible (TOPO1b, #949, 19/11)

L'audit de préparation (`/api/audit` : NSG, sauvegarde, calcul, et les adresses des VM) se relit
toutes les 5 min. Quand il ne se lisait pas, les cartes perdaient leurs coches et leurs adresses
sans rien dire, et seul le point du nœud GLORFINDEL passait au rouge. Jonathan a choisi une bande
sur une maquette (ligne « Un audit illisible » des décisions, plus haut).
- **Rien n'a été lu** (premier audit en échec) : au-dessus des cartes, « ⚠ Readiness audit not read:
  <raison> · checks and addresses unknown on every card · next try within 5 min ».
- **Le dernier bon audit est gardé** (un rafraîchissement en échec après lui) : « ⚠ Readiness audit
  not read: <raison> · cards show the read of HH:MM:SS UTC ». Les cartes gardent ce qu'il disait.
- **Une réponse qui n'est pas un audit est un échec** : un code HTTP d'erreur, ou un corps sans
  `audits`. Avant, une erreur HTTP dont le corps est du JSON (un 404 ou un 422 `{detail}`, celle
  d'un mandataire) se lisait comme un audit sans VM, et toutes les cartes se taisaient. Un corps qui
  n'est pas du JSON (la 500 de Starlette) échouait déjà à la lecture.
- Un audit relu retire la bande. La raison vient du navigateur ou du serveur : elle passe par `_attr`.

Mesuré dans Chromium sans tête, sur la console du jeu d'exemple avec un audit qui échoue à la
demande : la bande, dans ses deux formes, au-dessus des cartes ; sa disparition au retour de
l'audit ; la coquille reconstruite sans erreur après le retrait de `#topo-body` ; après un
redimensionnement de la carte défilée, chaque fil sur sa carte.
Tests : `tests/unit/test_console_audit_band.py`, `tests/unit/test_console_topology.py` ; mutants
M6501–M6510 (`scripts/mutants/TOPO1b.py`).

### L'identité d'une VM sur sa carte (VMI1, #971, 20/11)

Le survol du nom d'une VM ne redonnait que son nom. La page connaît pourtant son ID complet, d'où
se lisent son abonnement et son groupe de ressources, l'espace de détection qui l'a découverte et
son dernier battement (`resource_id`, `monitoring_backend`, `last_seen`, déjà dans `/api/state`).
Jonathan a choisi l'option A sur une maquette (ligne « L'identité d'une VM » des décisions).
- **Au survol du nom**, l'infobulle du navigateur, un champ par ligne : le nom, « resource group »,
  « subscription », « detected by » (l'espace et l'âge du battement), puis l'ID complet. Elle ne
  se copie pas, et un téléphone n'a pas de survol : c'est le rôle du bloc.
- **Sur la carte dépliée**, un bloc sous les coches : le nom, le groupe, l'abonnement et l'ID, chacun
  copiable d'un clic, puis « detected by », qui se lit seulement. L'ID tient sur deux lignes au plus,
  entier au survol et à la copie.
- **La valeur est elle-même le bouton** de copie, comme une adresse (IPS1). La maquette montrait un
  bouton ⧉ à côté : hors contexte sûr, la copie sélectionne le texte du bouton cliqué, et un ⧉ ne
  copierait que « ⧉ ».
- **Le nom déplie toujours la carte**, et la carte repliée ne change pas. L'ID se lit sans casse :
  ceux de Log Analytics arrivent en minuscules (`resourcegroups`). Une carte rangée sous un nom sans
  ID (`discovered:<nom>`) ne dit pas d'ID.
- Le toast d'une copie raccourcit une valeur longue (son début et sa fin) ; la copie reste entière.

Mesuré dans Chromium sans tête, sur la console du jeu d'exemple : l'infobulle et ses cinq champs ; le
clic sur le nom qui déplie ; le bloc ; l'ID entier (149 caractères) copié d'un vrai clic, en contexte
sûr comme hors contexte sûr (`http://console.test`), la carte restant dépliée ; une valeur piégée
écrite en texte.
Tests : `tests/unit/test_console_vm_identity.py` ; mutants M6673–M6682 (`scripts/mutants/VMI1.py`).

### La page sur un téléphone (MOB4, #972, 20/11)

> **Retiré par OCT1** (#1240, 26/11) : les fils, qu'il fallait cacher au téléphone. Le tableau y est la vue par défaut ; une tuile (la ligne ouverte, le panneau de la 360°) y prend toute la largeur.

Mesuré à 390 px de large (émulation mobile, jeu d'exemple) : la page n'avait aucune règle pour un
petit écran. La colonne de gauche (TO JUDGE et LIVE FEED) a une largeur fixe de 390 px : elle prenait
tout l'écran, la carte de l'infra avait 0 px, l'en-tête débordait à droite, et le navigateur dézoomait
la page (930 px de large pour un écran de 390). Jonathan a choisi l'option A sur une maquette (ligne
« La page Glorfindel sur un téléphone » des décisions).
- **Sous 760 px**, trois onglets sous l'en-tête (`#m-tabs`) : To judge, Infra, Feed. Une section à la
  fois, celle que `body[data-m]` nomme, avec son propre défilement ; la liste à juger n'est plus
  coupée à 45vh. Par défaut, To judge quand des cartes attendent, sinon l'infra, jusqu'à ce que
  l'opérateur choisisse un onglet ; puis le sien. Un badge dit combien de cartes attendent. La
  configuration (`/config`) s'ouvre dans l'onglet Infra, et les deux autres onglets répondent pendant
  qu'elle est ouverte (la relecture l'a trouvé : ils ne répondaient pas). La page prend la hauteur du
  petit viewport (`100dvh`) : `100vh` est celle du grand, sous la barre du navigateur d'un téléphone.
- **L'infra sur un téléphone** : ses modules (DETECT, PROTECT, RECOVER) empilés, ses cartes l'une sous
  l'autre, sur toute la largeur, sans les fils. Les fenêtres tiennent dans l'écran, les larges aussi
  (`.modal.wide`, plus spécifique, l'emportait : la carte à juger s'ouvrait sur 500 px, de x = −55).
- **L'en-tête commun** (`console.css`) passe à la ligne, sans la version, le séparateur ni l'heure : une
  ou deux lignes, sur toutes les pages.
- **Rien ne change au-delà de 760 px.** Toutes ces règles sont dans un seul bloc `@media (max-width:
  759px)`, le dernier de la feuille (une media query n'ajoute pas de poids : une règle de base écrite
  après lui l'emporterait). Hors du bloc, une seule règle : la barre d'onglets cachée.
- Overview et Dagorlad restent pour grand écran : un lot à part, une fois la page Glorfindel essayée sur
  un téléphone.

Mesuré dans Chromium sans tête, en émulation mobile (390 × 844, toucher) : la page à 390 px sans dézoom
ni débordement ; l'en-tête sur deux lignes ; To judge par défaut, ses boutons de verdict dans l'écran ;
un toucher sur Infra et Feed montre la section ; les cartes sur toute la largeur, les fils cachés. À
1440 × 900 : la barre cachée, la colonne de gauche à 390 px, l'infra à 1050 px, les fils dessinés ;
TOPO1 (34 fils sur 34 après le tick, défilé) et TOPO1b (la bande, deux tracés pour deux
rafraîchissements) tiennent.
Après la relecture : la carte à juger ouverte depuis TO JUDGE tient de x = 12 à 378, ses boutons
dans l'écran ; sur `/config`, un toucher sur To judge, puis Feed, montre la section.
Tests : `tests/unit/test_console_phone.py` ; mutants M6683–M6697 et M6710–M6712 (`scripts/mutants/MOB4.py`).

### Overview et Dagorlad sur un téléphone (MOB5, #975, 20/11)

La suite de MOB4 (la page Glorfindel). Mesuré à 390 × 844, en émulation mobile, sur le jeu d'exemple :
sur `main`, les trois pages étaient dézoomées à 908 px (l'en-tête débordait). Avec l'en-tête de MOB4,
Overview tient ; il restait Dagorlad. Son tableau est une grille de 360 px, d'une colonne souple et de
380 px : le plan et les cibles sortaient de l'écran (jusqu'à 920 px). Sa vue Runs a trois colonnes :
les fenêtres d'exercice et les campagnes y faisaient 1 px de large, et la matrice (500 px) débordait.
Jonathan a choisi sur une maquette (lignes « Le tableau de Dagorlad » et « La vue Runs » des décisions).
- **Le tableau, sous 760 px : trois onglets**, Red, Targets, Plan. Le geste est celui du tableau : un
  toucher sur une carte rouge (`pick`), puis sur une cible (`aim`). Une carte rouge prise ouvre Targets,
  sous un bandeau qui la nomme ; un fil tiré ouvre le plan, dont le badge dit le nombre de fils. Les fils
  dessinés entre les colonnes et la poignée de glisser sont laissés de côté : le plan liste les fils.
  La demande reste une commande à lancer depuis le poste (`make orodruin-exercise`).
- **La vue Runs, sous 760 px : trois onglets**, Windows, Campaigns, Coverage ; par défaut les fenêtres,
  et un lien vers une campagne (`?campaign=`) ouvre la sienne. La vue de Gothmog n'a pas de campagnes :
  ni leur colonne ni leur onglet (la relecture l'a trouvé : une page vide). Les lignes de la matrice se replient sur
  deux lignes : l'ID et le nom, puis l'historique et l'état.
- **Des verdicts au doigt** (Jonathan, 20/11 ; ils faisaient 54 × 16 px) : dans la liste TO JUDGE et la carte
  de JUG1 (`.judge-actions`), Right, Wrong et Unsure à 44 px de haut sur une ligne (depuis VRD1 : Right, False
  alarm, Too strong après un geste, et Unsure), la note sur sa ligne
  au-dessus en 16 px (sous 16 px, Safari sur iOS zoome sur le champ à chaque toucher) ; Confirm et Refuse
  d'un verdict proposé à 44 px aussi.
- **Un défaut de VP1 corrigé à toutes les largeurs**, le seul changement de MOB5 sur grand écran : Confirm et
  Refuse étaient dans la ligne de la proposition, coupée à deux lignes par son style en ligne ; une
  proposition de longueur ordinaire les mettait sous la coupe, cachés dans la liste TO JUDGE (mesuré à
  1440 px : 2 sur 2). Ils sont maintenant sous la ligne, dans un conteneur à eux (`.judge-proposed`).
- **Overview** : rien à changer. Un test garde sa feuille sans largeur fixe au-delà de 360 px.
- **Rien d'autre ne change au-delà de 760 px** : un bloc `@media (max-width: 759px)` par page, le dernier
  de sa feuille, comme MOB4.

Mesuré dans Chromium sans tête. À 390 × 844 (toucher), avec l'en-tête de MOB4 : les trois pages sans
dézoom ni débordement ; sur le tableau, Red par défaut, un toucher sur T1041 ouvre Targets sous
« T1041 picked — tap a target », un toucher sur une cible ouvre le plan (badge 1, le fil nommé) ; sur
Runs, Windows par défaut, puis Campaigns et Coverage, les lignes de la matrice dans l'écran. À 1440 ×
900, Dagorlad est identique à `main` : les colonnes du tableau (360, 700, 380 px), la poignée, le fil
dessiné, les trois colonnes de Runs (522, 418, 500 px).
Les verdicts, mesurés à 390 px : dans la liste, la carte de JUG1 et le verdict proposé, chaque bouton à
44 px de haut, aucun hors de l'écran ni coupé, la note en 16 px ; à 1440 px, Confirm et Refuse visibles
dans la liste (0 coupé), le reste identique (verdicts à 16 px, note en 10 px, la carte de JUG1 à sa place).
Tests : `tests/unit/test_console_phone_dagorlad.py`, `tests/unit/test_console_phone_verdicts.py` ; mutants
M6698–M6709, M6713, M6714, M6730–M6732 et M6749 (`scripts/mutants/MOB5.py`).

**Le Plan au doigt (DGB1, #1199, 25/11).** Mesuré à 390 × 844 sur main : dans l'onglet Plan, chaque bouton faisait 17 px
de haut (Request, Clear, Stop all, ceux des drills), les champs d'un drill 11 px (Safari sur iOS zoome dessus à
chaque toucher), et le tableau du plan 449 px de large pour un écran de 390 : le ✕ d'un fil était hors de
l'écran (x 431–453), atteint seulement en faisant défiler le plan de côté. Sous 760 px, désormais : les boutons
du plan, des drills et du drill de la semaine font 44 px de haut (la règle de MOB5 pour les verdicts), le ✕ d'un
tableau 44 × 44 px, les champs 16 px. Chaque ligne d'un tableau de l'onglet tient sur ses lignes, dans l'écran :
un fil et un fil à placer (sa technique, sa cible et son verdict sur la première, ce qu'il faut attendre sur la
seconde, son ✕ au bout), un drill (son nom, sa couche, son auteur ; ses fils ; Load et YAML au bout, sur leur
ligne — le tableau des drills faisait 456 px sur main, ses Load à x 370–427) et une ligne de la demande suivie (le
tableau faisait 1 027 px ; les cartes d'un run viennent après le run, avant son verdict). Un nom long, et sa zone,
passent à la ligne, jamais rognés : c'est ce qu'on vérifie avant d'envoyer un fil (la relecture : une ellipse
cachait la zone `production` d'un nom de 63 caractères). Au-dessus de 760 px, rien ne change (mesuré à 1600 px ;
un nom de cible très long y fait déborder le plan comme sur main). Mesuré dans Chromium sans tête, avec le banc
de la relecture : des fils posés, le formulaire d'un drill ouvert, deux fils à placer, un nom long, une demande
suivie ; rien hors de l'écran, rien de rogné, aucune erreur JS. Tests : `tests/unit/test_console_phone_plan.py` ;
mutants M7706–M7711 (`scripts/mutants/DGB1.py`).

### Un verdict plus fin : « fausse alerte » ou « action trop forte » (VRD1, #1285, 27/11)

La décision de Jonathan du 24/11 : un « wrong » distingue la fausse alerte (rien ne s'est passé) de
l'action trop forte (le signal était vrai, le geste trop fort). Partout où une carte se juge (la liste TO
JUDGE, la fenêtre de sa carte, la bulle du ciel), les mêmes boutons (`_verdictBtns`) : **✓ Right**, **✗ False
alarm**, **✗ Too strong** — seulement sur une carte qui a fait un geste (`gesture`, que `/api/to-judge`
porte sur chaque carte) —, **? Unsure**. Sur une carte sans geste, un « wrong » est une fausse alerte : le seul
« wrong » offert. Chaque bouton appelle l'action de sa place (`judgeCard`, `judgeFromModal`,
`judgeFromBubble`) avec l'identifiant, le verdict et la cause, que `judgeCard` envoie
(`POST /api/escalations/<id>/verdict`, `{ verdict, note, cause }`) ; le magasin refuse « too strong » sur
une carte sans geste, quoi que la page envoie. La route répond comme avant sans cause, et dit la cause
quand il y en a une ; son code neuf est dans `glorfindel/verdict_cause.py` (`asked`) : `api.py` est à son
plafond. Le lot de JUG3 aussi : **✗ False alarm** pour chaque carte, **✗ Too strong** seulement quand chaque
carte cochée a fait un geste ; le récapitulatif et le bilan disent la cause (« Judge 3 cards wrong · too
strong? »). Un verdict donné se dit avec sa cause (`_verdictSaid`, « judged: wrong · false alarm ») ; un
« wrong » d'avant VRD1 se lit « wrong », comme avant. Une colonne étroite passe les quatre boutons à la
ligne (`.judge-actions`, `flex-wrap`), jamais hors de la carte. L'accueil dit, sous WRONG DISRUPTIVE, les
fausses alertes et les actions trop fortes ; le taux garde sa définition, les deux causes y comptent
([`observation.md`](../observation.md), « Le rapport »). Rien du dehors n'est écrit brut : les libellés et
les causes sont des mots de la page (`test_console_escaping`). Les fichiers du ciel (`infra_sky*`) ne
changent pas. Tests : `tests/unit/test_verdict_cause_console.py`, `tests/unit/test_verdict_cause.py` ;
mutants M8286–M8295 (`scripts/mutants/VRD1.py`).

### Juger plusieurs cartes (JUG3, #980, 20/11)

Le 20/11, Jonathan a jugé une à une 35 cartes, dont 11 venues d'un même `terraform apply`. Il a tranché
sur une maquette, une question à la fois (les quatre lignes « JUG3 » des décisions).
- **Où** : une case sur chaque ligne de TO JUDGE (« select all » en tête), et la fenêtre d'un groupe : une
  tuile qui replie au moins deux cartes à juger montre « to judge ×N ▸ », qui ouvre leur fenêtre, rangée
  par règle, avec « select this rule » et « select all ». La case garde son clic : la ligne, elle, ouvre
  sa carte (JUG1). Depuis JUG6 (29/11), la fenêtre de sa VM : une case par carte à juger, une par groupe,
  « select all » ; la barre donne aussi un Ack et un Skip pour toutes (plus bas, JUG6).
- **Ce que reçoit chaque carte** : exactement ce que fait son propre bouton, son verdict et la note, puis
  son acquittement (16/10), une carte après l'autre, chaque réponse lue. Chaque carte garde son propre
  verdict : la précision, le taux « isoler/bloquer à tort » et la mémoire restent justes. Jamais d'action :
  ni « Approve & execute », ni un verdict proposé (VP1) confirmé à la place de l'opérateur.
- **Avant d'écrire** : un récapitulatif, « Judge N cards wrong? », le nombre de cartes par règle et la note.
  Une sélection de plusieurs règles le dit dès la barre (« ⚠ 2 rules in the selection ») : un Wrong pour
  onze cartes d'un même apply en marque une vraie alerte fausse, si l'une l'était.
- **Le bilan, carte par carte** : ✓ jugée et acquittée ; ⚠ jugée mais pas acquittée, avec la raison
  (« Ack it on its tile ») ; ✗ pas jugée, avec la raison, et restée cochée pour un nouvel essai. Les
  autres continuent. La note ne part qu'avec son lot : gardée pour réessayer celles qui ont échoué,
  jamais pour le lot suivant.
- **Une carte jugée ailleurs entre-temps** (le bot, un autre onglet) : le serveur accepte un second
  verdict, comme le bouton d'une carte seule (`set_verdict`). La liste est donc relue à la confirmation,
  et une carte qui n'est plus à juger est laissée telle quelle (« ↷ left as it was »), sans aucun POST.
  Une liste qui ne se relit pas (une erreur, un refus, une réponse sans ses cartes) n'écrit rien : chaque
  carte est dite « not judged — the list could not be read again » et reste cochée ; jamais la liste du
  récapitulatif prise pour la relecture (la relecture l'a trouvé). Reste ouvert : un verdict donné
  ailleurs pendant le lot lui-même serait réécrit. Le fermer demande une garde côté serveur (un verdict
  qui refuse une carte déjà jugée), hors de la console ; Driver l'ouvre en suite.
- **Un seul lot à la fois pour la page** : la liste et la fenêtre d'un groupe peuvent tenir les mêmes
  cartes. Pendant un lot, un autre est refusé (« ⏳ A batch is being judged: wait for its end »), et la
  fenêtre du groupe rouverte pendant le sien se montre telle quelle, sa progression comprise, jamais
  remise à zéro sous lui.
- **Les lignes du bilan** se distinguent : deux cartes d'une même action sur une même VM portent les 8
  premiers caractères de leur id, comme `glorfindel pending` les montre.
- **Le rafraîchissement de 30 s de TO JUDGE** garde ce qui est tapé et où : la note d'une carte, celle du
  lot, le champ où est l'opérateur, son curseur. Au téléphone, un champ redessiné sous le doigt fermait
  le clavier. Les notes par carte s'effaçaient déjà avant JUG3 ; corrigé du même coup.
- **La fenêtre du groupe** garde ses cartes depuis son ouverture (une carte acquittée sort de l'état) et
  le verdict de chacune ; elle se redessine avec la liste, et n'est écrite que si elle est la fenêtre
  ouverte : fermée pendant un lot, une autre fenêtre ouverte à sa place reste intacte.
- **Au téléphone** (le bloc de MOB4) : la case de 20 px dans une zone de 44 × 44 px, dont les marges
  rendent la place (la ligne garde sa hauteur), posée au-dessus des rangées suivantes de la ligne : sans
  cela, ses 10 dernières rangées tombaient sur la raison de la carte, qui l'ouvre (81 % de la zone
  touchable, mesuré par la relecture ; 100 % depuis) ; « select all » et « select this rule » à 44 px ; la
  note du lot en 16 px ; ses verdicts et la confirmation à 44 px. Le lien « to judge ▸ » ou « ×N ▸ » d'une
  tuile à 44 px de haut, rendus par ses marges (la rangée garde sa hauteur, rien d'autre de touchable
  dessous). Toucher le reste de la ligne ouvre la carte, comme avant.

Mesuré dans Chromium sans tête, sur un jeu de sept cartes (trois instantanés sur une VM, de deux
règles ; le reste sur deux autres), à 1440 × 900 et à 390 × 844 avec le toucher :
- deux cartes cochées, une note, Wrong : le récapitulatif « Judge 2 cards wrong? », 2 × la règle, la note ;
  aucun POST avant la confirmation ; puis, dans le magasin, le verdict, la note et l'acquittement de
  chacune ;
- un refus au milieu (le verdict de la 2ᵉ, l'acquittement de la 3ᵉ, refusés par un faux `fetch`) : la
  1ʳᵉ jugée et acquittée, la 2ᵉ dite et restée cochée, la 3ᵉ jugée et dite non acquittée ; rien d'autre que
  `/verdict` et `/ack` ;
- une carte jugée par une autre voie entre le récapitulatif et la confirmation : laissée telle quelle,
  son verdict d'origine gardé, aucun POST pour elle ;
- la fenêtre « ×3 » rangée en deux règles, « ⚠ 2 rules in the selection », le récapitulatif par règle,
  puis chaque ligne « judged: unsure », plus aucune case ;
- la note et le focus gardés après `refreshObservation()`, dans la liste et dans la fenêtre ;
- la liste qui ne se relit pas (le GET refusé, puis une réponse sans `cards`), une carte jugée ailleurs
  juste avant : aucun POST, les deux cartes dites et restées cochées, le verdict d'ailleurs gardé ;
- la fenêtre du groupe fermée pendant son lot : un lot refusé dans la liste (le toast), la fenêtre
  rouverte sur sa progression, le lot mené à son terme ;
- au téléphone, la case 20 × 20 px, sa zone 44 × 44 px touchable en entier (484 points sur 484 par
  `elementFromPoint`) sans toucher la carte du dessus, la barre dans l'écran, ses boutons à 44 px, la note
  en 16 px ; un toucher sur la case n'ouvre pas la carte ; les liens des tuiles à 90 × 44 et 74 × 44 px,
  touchables en entier, rien dessous ;
- aucune erreur JS.

Tests : `tests/unit/test_console_judge_batch.py` ; mutants M6734–M6748, M6765–M6767 et M6780–M6787
(`scripts/mutants/JUG3.py`).

**La barre sur deux lignes** (JUG13, #2186, 23/12). Jonathan, sur deux captures de TO JUDGE : « pas fan de
l'agencement des boutons, j'aurai préféré 1 ligne selected + note et 1 ligne avec les boutons ». La note et les
verdicts se partageaient une ligne qui se repliait où elle pouvait : à 440 px, « Right » et « False alarm » à côté
de la note, le reste dessous ; à 380 px, trois lignes mêlées. Désormais :
- **la première ligne** : « N selected », la note sur toute la place que laissent le compte et « clear », qui
  vide la sélection et va avec son compte. La note part d'une base de 50 px : « clear » reste sur la ligne du
  compte tant que la barre fait au moins 185 px environ. Sous 185 px de barre, « clear » passe seul en bout de la
  ligne suivante (avec une base de 140 px, c'était déjà le cas sous 275 px environ) ;
- **la seconde** : les boutons, en deux groupes, les verdicts (Right, False alarm, Too strong, Unsure) puis Ack et
  Skip. La ligne ne se coupe qu'entre les deux groupes. Le bord gauche du second groupe sert de séparateur, et il
  est coupé quand le groupe commence une ligne (un `clip-path` à gauche seulement, qui garde l'anneau de focus des
  boutons). Hors du téléphone, un groupe qui ne tient pas sur sa ligne replie ses propres boutons ;
- **au téléphone** : le compte et « clear » en tête, la note en dessous, puis les boutons, toujours à 44 px. Ack et
  Skip passent sous les verdicts sur un écran étroit (jusqu'à 560 px environ), à côté d'eux au-delà (600 px et
  plus). Les boutons s'y partagent la ligne : à la plupart des largeurs, « ✗ False alarm » et « ✗ Too strong »
  tiennent sur deux lignes de texte dans leur bouton.

Mesuré dans Chromium sans tête, avec la barre de la page (`_batchPanel`) : dans le ciel à 440 et 576 px, puis
dans la fenêtre d'une VM à 520 et 700 px, une seule ligne de boutons ; à 380 px, les verdicts puis Ack et Skip,
sans séparateur en début de ligne ; à 300 px, Unsure seul sur sa ligne, aucun texte coupé ; des barres de 180 à
440 px pour « clear » ; au téléphone, de 360 à 759 px. Tests : `tests/unit/test_console_judge_batch.py` ; mutants
M10042–M10044 et M10046 (`scripts/mutants/JUG13.py`).

### Les cartes répétées de To judge (JUG7, #1817, 07/12)

To judge montrait chaque carte sur sa ligne, même quand plusieurs disaient la même chose : huit blocages
d'adresse d'un même brute force SSH faisaient huit lignes, et ce qui était neuf passait sous le
défilement. Jonathan a tranché sur une maquette, une question à la fois (les trois lignes « JUG7 » des
décisions) ; le code est dans `eregion_console/static/judge_group.js`.
- **Ce qui se groupe** : les cartes d'une même action, d'un même `escalation_type` et d'une même
  `rule_name`, le réel et les exercices à part, dès deux cartes ; une carte seule est dessinée comme
  avant. **Une carte sans règle ne se groupe jamais** : deux décisions du modèle sans règle (deux
  « Isolate VM » sur deux VM) restent deux lignes. C'est une lecture de « même règle », que Jonathan
  peut contester. La clé du groupe est écrite en JSON : aucun séparateur qu'un nom de règle pourrait
  contenir ne mêle deux groupes.
- **Une exception, les signaux non traités (SKY17, #1857, 07/12, sur maquette)** : une carte « Signal not
  processed » (`cycle_failed`, sans action ni règle : le modèle n'a pas répondu) dit la même chose sur chaque
  VM. Une panne du modèle donnait une ligne par VM : 30 VM, 30 lignes. Ces cartes tiennent maintenant sur une
  ligne, le réel et les exercices à part, sous le titre de leurs cartes (« Signal not processed — triage by
  hand »). La seconde ligne dit « no rule » à la place d'une règle, puis ses VM et ses techniques. Les autres
  cartes sans règle restent seules : une décision du modèle, un geste, un drain, une probation. Une carte
  `cycle_failed` qui porte une règle se groupe par sa règle, comme les autres.
- **La ligne du groupe** : en tête, l'action et le nombre de cartes (« Block suspicious IP · 8 cards »,
  jamais « ×8 », qui se lirait comme les occurrences d'une carte), puis « critical » si une de ses cartes
  l'est, et son heure, celle de sa première carte. « critical » est dans la tête, jamais en fin de la
  seconde ligne, qu'un coin étroit du ciel coupe. Mesuré à 300, 250 et 200 px : l'action se raccourcit
  (jusqu'à disparaître à 200 px), puis l'heure ; le nombre et « critical » restent. La seconde ligne dit
  ce qu'elles couvrent (« 4 addresses · 2 VMs · rule ssh-bruteforce · T1110 ») et « ⚠ N time
  unreadable » si une heure ne se lit pas. Au survol : chaque cible et son adresse.
- **Les cibles** sont nommées comme la carte les nomme (`_jcTarget`) : « VM vm1 », « user alice »,
  « the control plane ». Plusieurs cibles d'un même genre se comptent par lui (« 2 VMs »,
  « 2 identities ») ; des genres mêlés, « N targets ». Une carte sans cible (avant AL1c) est nommée par
  sa ressource, et compte comme une VM si son identifiant est celui d'une VM.
- **Sa place** : celle de sa première carte, dans l'ordre de `/api/to-judge` (la plus récente d'abord,
  les heures illisibles en tête). Une carte plus ancienne d'une autre règle entre deux cartes du groupe
  vient après lui.
- **Replié à l'ouverture** ; un clic sur la ligne, ou sur son ▸, le déplie, ses cartes en retrait sous
  elle, dessinées par `judge_card.js` comme une carte seule : leur clic ouvre la fenêtre de leur VM
  (`openJudgeLine`), leur case les coche. Ce qui est déplié le reste aux rafraîchissements, en mémoire de la page (jamais
  `localStorage`). `?card=` déplie le groupe qui tient la carte, puis la fait défiler. Dans le ciel,
  déplier ou replier replace les listes aussitôt (`_skyLists()`, `_skyPlaceAll()`), comme une ligne de
  GUARDRAILS (SKY14).
- **Au clavier** : le ▸ est un bouton (`grp-fold`, `aria-expanded`), qu'on atteint par Tab depuis la
  case du groupe ; Entrée déplie le groupe, le focus reste sur le ▸ redessiné, et le Tab suivant entre
  dans ses cartes. La ligne garde son clic, sans `role="button"` autour d'une case.
- **Sa case** coche ses cartes pour la barre de jugement en lot (JUG3), parmi celles que montre la liste
  (le filtre « held by the action breaker », GRD1, s'applique) ; à demi cochée, avec « N checked »,
  quand seules quelques-unes le sont ; « N checked » ouvre alors la seconde ligne. Son clic ne déplie
  pas le groupe. « select all » coche toujours toutes les cartes.
- **Affichage seulement** : rien n'est écrit, chaque carte garde son verdict (la précision, le taux
  « isoler/bloquer à tort » et la mémoire restent justes), le compteur de To judge compte les cartes.
  La fenêtre « details » d'une VM ne change pas.
- **Limite** : une note tapée dans une carte dépliée est perdue si l'on replie le groupe avant de
  l'envoyer, comme avec le repli « ▸ more » d'une carte.

Mesuré sur la maquette avec 14 cartes (8 blocages d'un brute force SSH sur 4 adresses et 2 VM, 2
attributions de rôle, 4 cartes seules) : 6 lignes au lieu de 14 ; dans le ciel, 277 px au lieu de 621 ;
dans la colonne de la vue tableau, 865 px au lieu de 2 556 ; aucune erreur JS.

Tests : `tests/unit/test_console_judge_group.py` (judge_group.js et `renderToJudge` exécutés) ; mutants
M2138–M2145, et M2596–M2599 après la relecture r1 (`scripts/mutants/JUG7.py`).

### Les cartes de la watch : le disjoncteur du modèle (MBV1, #1175, 25/11)

Une carte `model_budget_tripped` (PRT2) dit que le disjoncteur du modèle a sauté : jusqu'à minuit UTC,
une détection grave passe par le chemin du code et une ordinaire devient une carte, sans que le modèle la
voie. Elle est écrite sans ressource (`resource_id: ""`). Elle n'apparaissait nulle part dans la console.
Ce n'est pas une décision, donc elle n'est pas dans TO JUDGE, et la console lui donnait une tuile au nom
vide, jamais dessinée. C'est mesuré dans Chromium sur la 0.6.7, en vérifiant DOC9. Jonathan a tranché sur
une maquette (les deux lignes « MBV1 » des décisions).
- **Sur le nœud GLORFINDEL** : une bande rouge, « ⚡ MODEL BREAKER ×N · last HH:MM:SS UTC » (les autres cartes de la
  watch nommées après depuis SKY12 : « · the watch: logs silent »), ouvre la
  fenêtre des cartes de la watch. Chaque carte y est entière : son titre, son heure, sa raison jamais
  coupée (elle dit ce qui s'arrête et jusqu'à quand), ses étapes, son Ack ; « Ack all » quand il y en a
  plusieurs. Chaque Ack lit sa réponse : un refus est dit, jamais annoncé fait. La fenêtre suit l'état :
  une carte acquittée en sort, une carte venue y entre.
- **Dans l'en-tête, sur toutes les pages** : une pastille « ⚡ model breaker ×N » près de « watch » (« watch » a quitté
  l'en-tête depuis HRT1, la pastille y reste),
  tant qu'une carte du disjoncteur est ouverte. `/api/watch/status`, que l'en-tête lit toutes les 15 s,
  porte leur nombre (`model_breaker`, 0 quand le magasin ne se lit pas). Depuis Overview ou Dagorlad, la
  pastille mène à `/glorfindel?watch`, qui ouvre la fenêtre ; sur la page Glorfindel, elle l'ouvre sur
  place, et suit chaque lecture de l'état.
- **L'Ack ferme la carte, pas le disjoncteur** : le disjoncteur se réarme à minuit UTC
  (`model_budget._roll`), celui du fournisseur dès qu'un appel est servi, sans jamais lire les cartes.
  L'infobulle de la pastille et le pied de la fenêtre le disent ; rien ne promet un retour du modèle par
  l'Ack (la relecture l'a trouvé).
- **Une carte que la page ne sait pas ranger n'est jamais perdue** : toute carte sans ressource est une
  carte de la watch, quel que soit son type, et se montre sur le nœud, jamais sur une tuile.
- **Au téléphone** (le bloc de MOB4) : la bande dans l'onglet Infra, et les Ack à 44 px de haut.
- Rien ne change côté Glorfindel : la carte garde son type et sa ressource vide. Elle reste hors de TO
  JUDGE.

Mesuré dans Chromium sans tête, sur le jeu d'exemple et deux cartes du disjoncteur écrites comme
`model_budget._emit` les écrit (le compte illisible, la part des ordinaires), à 1440 × 900 et à 390 × 844
avec le toucher :
- la pastille sur Overview, Dagorlad et Glorfindel, l'en-tête sans débordement ; un clic depuis Dagorlad
  mène à `/glorfindel?watch`, la fenêtre ouverte ;
- plus de tuile au nom vide ; la bande sur le nœud, les fils toujours dessinés ;
- la fenêtre : deux cartes, leurs raisons entières (450 et 235 caractères, rien de coupé), six étapes,
  dans l'écran au téléphone (12 → 378 px) ; les Ack à 44 px au téléphone ;
- « Ack all » : deux POST `/api/action/ack`, les deux cartes `resolved` dans le magasin, puis la fenêtre
  « 0 cards », la bande et la pastille parties ;
- aucune erreur JS.

Tests : `tests/unit/test_console_watch_cards.py` ; mutants M7556–M7565 (`scripts/mutants/MBV1.py`).

### La ligne du disjoncteur des actions (DJA1, #1307, 29/11)

Le disjoncteur des actions ([`glorfindel.md`](../glorfindel.md), « Le disjoncteur des actions ») est dit sur
la page Glorfindel par une ligne au-dessus des cartes, avec les autres bandeaux (dans le ciel comme dans le
tableau), une ligne par compte — le réel, puis les exercices (deux comptes, 29/11 au soir) —, lue dans
`/api/state` (`breaker`, `envelopes`), qui lit le fichier de la watch sans rien écrire :

- **armé** : une ligne discrète, « Action breaker armed · N/5 isolations or blocks gone alone in 15 min » ;
- **sauté** : une bande rouge — depuis quand, combien d'actions retenues, que l'instantané part toujours, que
  l'approbation d'une carte retenue rend l'autonomie à son incident (la règle, la source), les incidents déjà
  rendus, et l'heure du réarmement, 15 min après le déclenchement ;
- **illisible** : la même bande rouge, sa raison : un état qu'on ne lit pas est dit sauté, jamais armé.

Chaque mot qui vient du fichier passe par `_attr`, chaque nombre par `Number` (#254). La carte retenue
(`action_breaker`) est une carte retenue comme les autres (`_HELD_TYPES`) : « Approve & execute ». L'alerte
(`action_breaker_tripped`) est une carte de la watch, sans VM : elle s'ouvre depuis la bande du nœud
GLORFINDEL (MBV1), et n'est pas une décision à juger.

DJA1b (#1386) : l'alerte dit son périmètre, « the whole fleet » pour le réel, « the exercises » pour les
exercices (`_escSaid`, par la source de la carte, comme `escalations.escalation_label` côté watch et
Discord). Le filtre de TO JUDGE depuis GUARDRAILS (`_judgeShown`) range une carte par le compte qui l'a
retenue (`breaker_envelope`) : la carte d'un exercice sur la sentinelle de production est avec le réel.
L'approbation d'une carte du disjoncteur dit, dans son toast, ce que le disjoncteur en a fait
(`verification.breaker`) : son incident rendu, ou rien, si la carte vient d'un déclenchement plus ancien.

### Le titre d'une carte de détection cloud, tiré de sa règle (RTT1b, #1174, 25/11)

Trois cartes « Entra ID identity change » venaient de `entra-sp-unusual-signin` : une connexion, rien
de modifié. Le titre venait du type de la carte (`identity_change`, `control_plane_change`), le même pour
toute détection sur une identité, et « Control-plane change » couvrait aussi Run Command et l'export d'un
disque. Jonathan a tranché sur une maquette (les trois lignes « RTT1 » des décisions). RTT1a (Glorfindel)
fait déclarer un titre à chacune des onze règles, et la carte le porte (`rule_title`). RTT1b, la console,
l'affiche.
- **La même relecture que le Python** (`glorfindel/rule_title.py`, `shown`), une seule fois pour toutes les
  pages (`Console.ruleTitle`, `console.js`) : une chaîne, non vide, d'au plus 80 caractères, sur une
  ligne, sans caractère de contrôle ni invisible, ses espaces réduits. Sinon le titre neutre de la
  famille, « Entra ID detection » ou « Control-plane detection ». La console ne montre jamais plus que ce
  que montre le Python. Le titre est du texte brut, échappé là où il s'écrit (#254).
- **Où** : la ligne TO JUDGE, la tuile (son titre, et sa ligne de contexte « <titre> (detection only) »),
  la fenêtre de la tuile, la carte de JUG1, la fenêtre « ×N » de JUG3, les lignes de son bilan, et les
  cartes d'un exercice dans la vue Runs.
- **Un groupe** (une action) réunit les cartes de détection seule de plusieurs règles. Il prend le titre
  de la règle seulement si toutes ses cartes le partagent ; sinon, le titre neutre et le nombre de
  règles de détection seule qu'il couvre (« Entra ID detection · 3 rules »). Sa ligne de contexte dit
  alors le type, et ne nomme pas la règle de sa première carte. La fenêtre de la tuile le titre de même
  (la relecture l'a trouvé : elle prenait le titre de sa première carte).
- **Trouvé en mesurant** : la carte de JUG1 et la fenêtre « ×N » nommaient une tuile à elle par sa clé
  (`plane:control`, `entra:identities`). Elles la nomment maintenant par son libellé, comme la fenêtre
  d'une tuile le faisait déjà.
- Le type et ses gardes ne changent pas.

Mesuré dans Chromium sans tête, sur le jeu d'exemple et des cartes écrites avec `rule_title`, à 1440 ×
900 et à 390 × 844 avec le toucher :
- des titres partagés : « Entra ID unusual sign-in » dans TO JUDGE, sur la tuile et dans la fenêtre
  « ×2 » ;
- des règles mêlées, dont une carte d'avant sans titre : chaque ligne de TO JUDGE a son titre, la tuile
  et la fenêtre disent « Entra ID detection · 3 rules » ;
- un titre de plus de 80 caractères, ou avec un caractère invisible : le titre neutre ; un titre qui tient
  du HTML reste du texte, rien ne s'exécute ;
- une carte du plan de contrôle : « Run Command by another caller », et sa carte de JUG1 nomme « the
  control plane » ;
- aucune erreur JS. La vue Runs n'est vérifiée que par les tests.

Tests : `tests/unit/test_console_rule_titles.py` ; mutants M7546–M7555 (`scripts/mutants/RTT1b.py`).

### La légende de la carte et ses fils (LEG1, #1181, 25/11)

La légende n'avait pas bougé depuis le début ; la carte, si. Un fil de carte avait cinq couleurs, et la
légende n'en nommait qu'une, violette : un blocage en attente se lisait « isolated », une règle proposée
« detect ». Une VM isolée avait un fil orange, mais un point et une bordure rouges. Une restauration était
cyan, puis bleue. Une carte Entra ID traçait un fil violet depuis PROTECT, qui n'y est pour rien. Le
point gris, les bordures qui pulsent et la bordure pointillée d'une VM exclue n'avaient pas de légende.
Jonathan a tranché sur une maquette, avec des exemples image par image (les quatre lignes « LEG1 » des
décisions).
- **La couleur dit l'action** : rouge isoler (ou une vérification ratée), orange bloquer, vert restaurer
  (la couleur de RECOVER), bleu ce que la détection demande (un verdict sur une carte Entra ID ou du plan
  de contrôle, une règle proposée), violet toute autre carte.
- **Le trait dit l'état** : pointillé qui coule du module vers la tuile tant qu'un humain doit agir,
  plein une fois fait. Une VM isolée en rouge plein, un blocage fait en orange plein (plus de tirets),
  une restauration en cours en vert plein. **Une action prise seule par Glorfindel ne trace pas de
  pointillé** : rien n'attend d'approbation, seul son verdict attend.
- **Le module d'où part le fil** : celui qui ferait l'action — PROTECT pour isoler et bloquer, RECOVER pour
  restaurer, DETECT pour une détection à juger ou une règle. Un fil par tuile et par sorte, quel que soit
  le nombre de cartes. **Chaque fil arrive à sa place** sur la tuile, dans l'ordre des modules d'où il part
  (`_WAIT_DX`, `_RESTORING_DX`) : DETECT à gauche (une détection à juger, −30), PROTECT au milieu (ses
  états faits : bloqué −6, isolé +6, un seul au centre ; puis, en attente, isoler +14, bloquer +22, une
  autre carte +30), RECOVER à droite (la restauration en cours +38, une restauration qui attend +46). Aucun
  fil n'en croise un autre avant d'arriver, aucun n'en couvre un autre, même venus du même module (la
  relecture l'a trouvé : trois fils de PROTECT au même point, le dernier couvrait les autres).
- **Les tuiles** : une VM qui restaure, verte et qui pulse (point et badge RESTORING compris) ; une tuile
  dont toutes les cartes sont des détections à juger, bleue — celle d'Entra ID, du plan de contrôle ou d'un
  groupe, et une VM dont les seules cartes sont des détections du plan de contrôle rangées sur elle (un
  accès disque, un rôle à sa portée), après la restauration, l'isolation et le blocage.
- **Une table** (`_ACTION_MARKS`) pour ce que la carte dessine et ce que la légende dit : une marque
  dessinée est une marque dite. La légende a cinq lignes : Modules, Waiting, Done, Dots, Tiles.
- **Pour qui demande moins de mouvement** (`prefers-reduced-motion`), les fils et les tuiles ne bougent
  plus : le pointillé seul dit encore « en attente ». Une requête sur le mouvement, pas sur la largeur :
  le bloc du téléphone reste le seul bloc de largeur, et le dernier.

Mesuré dans Chromium sans tête, à 1600 × 1000 et à 390 × 844, sur un jeu où chaque sorte de carte attend
(un workspace et un coffre ajoutés : le jeu d'exemple n'en résout aucun, et sans eux les fils de DETECT et
de RECOVER n'ont pas de départ, comme avant) :
- une VM isolée avec une vérification ratée : rouge plein, et rouge qui coule à côté ; la carte de son
  isolation prise seule n'ajoute rien ;
- une VM bloquée, avec une restauration et une carte de posture qui attendent : orange plein, vert et
  violet qui coulent ;
- une VM qui restaure, avec une règle proposée : vert plein, bleu qui coule ; sa tuile verte pulse ;
- une VM avec une isolation et un blocage qui attendent : rouge et orange qui coulent ; bordure violette ;
- la tuile Entra ID : bleu épais qui coule depuis DETECT, bordure bleue ;
- la légende en cinq lignes ; aucune erreur JS ; mesuré par des captures agrandies de l'arrivée des fils
  sur chaque tuile (ce qui se voit), pas seulement par les chemins du SVG.

Au téléphone, la carte ne dessine pas de fils (MOB4 : `.topo-svg` caché) : les lignes Modules, Waiting et
Done de la légende y sont cachées, Dots et Tiles restent.

Tests : `tests/unit/test_console_legend.py` ; mutants M7591–M7600 et M7631–M7640 (`scripts/mutants/LEG1.py`).

> **Retiré par OCT1** (#1240, 26/11) : les fils de la pieuvre, leurs points d'arrivée et `_cardEdge`. La table des marques et la légende restent ; celle du tableau ne dit que Dots et Tiles, il ne trace aucun fil. La 360° dessine les fils, et LEG2 (#1244) la mène aux couleurs de cette règle.

### Entra ID et le plan de contrôle sur la carte, comme une VM (IDT1, #1182, 25/11)

> **Retiré par OCT1** (#1240, 26/11) : l'ordre glissé par l'opérateur, qui passait avant. Les deux tuiles restent en
> tête de la rangée du tableau, et la 360° les pose seules, hors des systèmes.

La tuile « Entra ID — identities » ne venait qu'avec une carte : violette, puis partie. Son absence ne
disait rien : surveillé et calme, ou pas surveillé du tout ? Jonathan l'a voulue comme une VM :
configurée et alimentée, toujours là (la ligne « IDT1 » des décisions).
- **Toujours là** dès qu'une règle de sa source (`azure_entra`, `azure_activity` pour le plan de contrôle)
  est active et liée à un backend (`/api/config`), en tête de la rangée (l'ordre glissé par l'opérateur
  passait avant, jusqu'à OCT1), reliée à DETECT seulement : le workspace porte ses journaux, Glorfindel n'agit pas sur
  Entra ID et n'en restaure rien.
- **Sa santé par le point**, avant ses cartes : rouge, le relevé d'une règle en erreur, ou la lecture d'une
  de ses tables en échec (une erreur n'est jamais « aucun journal ») ; gris **dès qu'une de ses tables**
  se tait depuis `silent_after_hours` (le seuil de la watch, `GLORFINDEL_LOG_SILENT_HOURS`, 24 h par
  défaut, lu dans `log_freshness` de `/api/watch/status`, LOGF1 — jamais un seuil de la page) : la règle
  de la carte `logs_silent` de la watch, qui s'ouvre pour cette table. Une table fraîche ne cache jamais
  une table muette (Jonathan, 25/11, sur la relecture). La ligne repliée nomme la table muette depuis le
  plus longtemps et son dernier journal ; au calme, elle montre le journal le plus ancien de ses tables.
  Vert sinon. Une table lue sans journal dans sa fenêtre compte comme muette. Une watch d'avant LOGF1 :
  vert ou rouge, jamais gris. Une lecture qui pend (`read_at` figé depuis plus de deux périodes de lecture,
  30 min) : gris aussi, jamais un vert périmé (la relecture de LOGF1). La raison courte sur la tuile, entière au survol et dépliée.
- **Ses tables** : celles du champ qui portent son plan (`plane`, `identity` ou `control`, LOGF1b) ; d'une
  watch d'avant LOGF1b, les cinq tables d'Entra ID que LOGF1 suit (AuditLogs, AADServicePrincipalSignInLogs,
  SigninLogs, AADNonInteractiveUserSignInLogs, AADManagedIdentitySignInLogs) ou AzureActivity. Une table
  remise par le budget de la watch (`deferred`, LOGF1b) n'est pas une lecture en échec : son dernier journal
  compte, et, jamais lue encore, elle n'est ni rouge ni grise (« not read yet »). Une entrée qui n'a pas la
  forme du champ (un objet avec `last`) est laissée de côté, jamais lue comme muette.
- **Ses cartes** : le fil bleu de DETECT et la bordure bleue tant qu'un verdict attend (LEG1) ; dans la 360°, le fil
  bleu qui coule depuis son workspace, et un cœur bleu (LEG2).
- **Dépliée**, comme le bloc d'identité d'une VM (VMI1) : la raison de son état, le tenant (ou
  l'abonnement) masqué comme dans Config, le workspace, quand la watch a lu ses journaux (« read »),
  l'âge des journaux par table (en jaune, une table muette), chaque règle (son titre, RTT1a, servi par
  `/api/config` ; en relève, sa dernière détection, ou son erreur), les certificats des identités managées
  mis de côté (MID1). Les âges y sont aussi quand une règle est en erreur ou que la lecture pend : « not
  read by this watch » ne se dit que du champ absent. La console ne lit pas Graph : Verify reste une demande à la watch, sur la carte.
- La légende dit le gris et le rouge d'une telle tuile, dans sa ligne Tiles.

Mesuré dans Chromium sans tête, à 1600 × 1000 et à 390 × 844, sur le jeu d'exemple (un workspace et les
règles du cloud liées ajoutés : il n'en lie aucune) et une `log_freshness` servie par scénario :
- sans le champ (une watch d'avant LOGF1) : les deux tuiles en tête, vertes, « not read by this watch » ;
- des journaux frais : vertes, l'âge des journaux sur la ligne repliée ;
- AuditLogs muet depuis 9 h (au seuil de 6 h du jeu), les connexions lues sans journal : Entra ID gris, « no log for 6 h or more »,
  le plan de contrôle vert ;
- une règle du plan de contrôle en erreur : rouge, sa raison au survol ;
- une connexion inhabituelle à juger : bordure et point bleus, « 1 card » en bleu ;
- dépliée : chaque clé sur sa ligne, sa valeur dessous ; aucune erreur JS, rien ne déborde.

Tests : `tests/unit/test_console_watched_tiles.py`, dont la règle de santé s'exécute : les fonctions de la page
dans Node ou un Chromium sans tête (`tests/unit/js_engine.py`, le premier moteur JavaScript de la suite ; sans
moteur, le test est sauté en local et échoue en CI) ; mutants M7601–M7610, M7649, M7650, M7659 et M7660
(`scripts/mutants/IDT1.py`).

### La carte groupée par abonnement ou par resource group, et ce qui est hors de portée (GRP1, #1189, 25/11)

Plusieurs workspaces peuvent découvrir des VM de plusieurs abonnements, et la carte les mêlait sans le
dire. Une watch n'agit pourtant que dans le sien (un abonnement par watch, `WrongSubscriptionError`).
Jonathan a choisi l'option B de la maquette (la ligne « GRP1 » des décisions).

> **Retiré par OCT1** (#1240, 26/11) : les couloirs de tuiles. « group by » range les lignes du tableau et les systèmes de la 360°, dans les mêmes couloirs (`InfraGroups.lanes`) ; ce qui est hors de portée se dit de même.
- **Le sélecteur** « group by », au-dessus de la carte : none (la carte d'avant), subscription, resource
  group. Le choix est gardé dans le navigateur (`glorfindel_group_by`), comme la vue : chaque navigateur a le
  sien, rien n'est écrit côté serveur. Un stockage qui refuse (une fenêtre privée) : none,
  et le choix tient le temps de la page. Le bouton garde le focus du clavier d'un rafraîchissement à l'autre.
- **Les files** : d'abord celles qui portent une VM (une tuile que PROTECT et RECOVER atteignent : une VM, un
  cluster, un NSG ; LANE1, #1226, Jonathan 26/11 sur une maquette : leurs fils ne traversaient plus les petites
  files, jusqu'à OCT1 qui a retiré les fils de la vue en tuiles), puis les autres — le tenant (la tuile Entra ID), les tuiles de l'abonnement entier (le plan de
  contrôle). Dans la première moitié, l'abonnement de la watch d'abord (« Glorfindel acts here », bordure bleue),
  les autres par leur nom (« seen, out of reach », bordure pointillée), un abonnement inconnu en dernier (une tuile
  sans identifiant : jamais dite hors de portée) ; dans la seconde, le tenant d'abord, puis l'abonnement de la
  watch, puis les autres. Un abonnement de la watch sans VM n'a pas de file dans la première moitié : sa file
  « Glorfindel acts here » vient alors après toutes les files de VM. Les fils vers une file « subscription unknown »
  pouvaient traverser les files hors de portée au-dessus d'elle, jusqu'à OCT1 : c'était rare, une tuile sans
  identifiant. Par
  resource group : une file par abonnement et par groupe, la
  tuile du plan de contrôle dans celle de l'abonnement. Dans sa file, chaque tuile garde l'ordre des tuiles
  (jusqu'à OCT1, celui que l'opérateur avait glissé ; glissée sur une autre tuile de sa file, les deux changeaient
  de place). Au téléphone, une file est un titre au-dessus de ses lignes, dans le même ordre, et les boutons du
  sélecteur font 44 px.
- **Le nom d'une file** : celui de l'abonnement quand la watch le sert (SUBN1, `subscriptions.names` de
  `/api/watch/status`, la clé l'identifiant masqué en minuscules), sinon l'identifiant masqué. Le nom vient
  du dehors : échappé. Deux abonnements d'un même nom : l'identifiant masqué à côté du nom, jamais deux files
  dites pareil.
- **Hors de portée** : l'abonnement lu dans l'identifiant de la tuile, comparé masqué à celui de
  `/api/config` (ses 8 premiers caractères, « … », ses 4 derniers, SEC1) : aucun identifiant nouveau n'est
  exposé, et `api.py` ne gagne aucun champ. La tuile passe en pointillé (gris au calme), porte la puce OUT OF
  REACH · DETECT ONLY, ne reçoit aucun fil de PROTECT, ni fil en attente de PROTECT ou de RECOVER ; ses boutons qui
  écrivent dans Azure (`_WRITE_HANDLERS` : approuver, isoler, lever, débloquer, restaurer, snapshot) sont
  retirés de la tuile et de ses fenêtres, jamais seulement grisés, et « Review & turn on » avec eux (le mode
  d'une VM où la watch n'agit pas : `_OOR_DROPS`, hors de la liste de la garde de lecture seule) ; son mode
  n'est ni montré ni réglable ; aucun fil fixe de RECOVER (le coffre lit ses éléments par leur nom : une VM
  d'un autre abonnement qui porte le nom d'une VM du coffre ne le reçoit pas).
  Ses cartes se jugent : Ack et le verdict restent ; une carte qui attendait une approbation dit « out of reach:
  detect only », jamais « pending approval » (Jonathan, 25/11). L'abonnement de la watch inconnu (pas de
  `/api/config`, ou sans abonnement) : rien n'est hors de portée, chaque tuile garde ses actions — une VM de la
  watch ne les perd jamais sur une donnée manquante, et le serveur reste le garde (`_same_subscription`,
  la décision de l'Orchestre sur la relecture) — et la barre « group by » le dit.
- **La logique** est dans `eregion_console/static/infra_groups.js`, sans page ni requête : la place d'une
  tuile, le hors de portée, les files, le choix gardé. La page la dessine ; la suite l'exécute telle quelle.
- La légende le dit, dans sa ligne Tiles : « excluded · out of reach », la bordure pointillée.

Mesuré avant LANE1 dans Chromium sans tête, à 1600 × 1000 et à 390 × 844, sur le jeu d'exemple et un second
abonnement (deux VM « Dev », dont une avec une isolation qui attend son approbation ; les noms servis comme SUBN1) :
- none : la carte d'avant, les VM Dev en pointillé avec leur puce ;
- subscription : trois files (tenant, « Production · Glorfindel acts here », « Dev · seen, out of reach ») ;
  aucun fil de PROTECT vers Dev, le fil de DETECT reste ;
- resource group : une file par groupe, la tuile du plan de contrôle dans celle de Production ;
- la VM Dev dépliée et sa fenêtre : Ack et Cmd, ni « Approve & execute » ni Snapshot ; sa carte dit « out of reach:
  detect only » ;
- le choix retrouvé après un rechargement ; un nom servi avec des balises écrit en texte ; aucune erreur JS,
  rien ne déborde.

Tests : `tests/unit/test_console_groups.py`, qui exécute `infra_groups.js` et ce que la page en lie (l'abonnement
de la watch lu dans `/api/config`, ce qui est retiré d'une tuile hors de portée, la barre) ; mutants M7651–M7658
et M7702–M7705 (`scripts/mutants/GRP1.py`).

Laissé pour plus tard (la relecture) : la référence est l'abonnement de l'environnement de la console (une suite
de SUBN1 publiera `subscriptions.own`).

> **Retiré par OCT1** (#1240, 26/11) : le glisser, les fils et l'ordre glissé, avec la vue en tuiles. Le reste
> tient : la clé de la tuile, son dépliage, sa fenêtre, sa ligne du tableau, son fil DETECT dans la 360° (`_skyModel`).

**Une tuile par ressource (TRID1, #1203, 25/11).** La carte rangeait chaque VM, carte et action close d'un nom
sous la première tuile de ce nom : une VM de l'abonnement de la watch et une d'un autre, toutes deux `web-1`,
faisaient une tuile — leurs cartes mêlées, la carte de l'autre abonnement sous la VM de la watch, ses boutons
agissant sur elle. Désormais :
- **La clé d'une tuile est sa ressource** (`key`) : son identifiant complet en minuscules (`_keyOf` : la même VM
  lue `RG-A` dans un fichier d'état et `rg-a` par la découverte, une seule clé — isolée, elle garde sa place et son
  dépliage), ou, sans identifiant, le nom sous lequel elle est rangée (`discovered:<nom>`, `entra:identities`,
  `plane:control`, `group:<id>`). Deux identifiants complets se comparent sans leur casse (celle d'Azure) ; un
  identifiant et un simple nom, par le nom, comme avant (`_sameAsset`).
- **La construction de la carte sort de `renderInfra`** (`_tileMap`) : la suite l'exécute telle quelle.
- **Tout ce qui visait une tuile par son nom la vise par sa clé** : l'identifiant dans la page (`asset-<clé>`), le
  dépliage, le glisser (jusqu'à OCT1), la fenêtre de ses cartes (`showEscModal(clé)`), le Cmd, les fils (jusqu'à
  OCT1 ; la découverte, l'état, la carte qui attend : `_cardTile`), la lueur d'un NSG (par les identifiants des VM qu'il gouverne), ce que
  Glorfindel a clos (`_handledLines`, par `_sameAsset`).
- **L'ordre glissé, gardé par nom avant**, se relisait en clés : un nom qui n'est qu'à une tuile reprenait sa place ;
  un nom que deux tuiles partagent était laissé, les deux trouvaient une place libre. Retiré par OCT1 : il n'y a plus
  d'ordre glissé (Jonathan, 26/11 : un ordre réglable dans le tableau viendra, TBL2, #1247).
- **Une VM hors de portée** ne compte plus parmi les VM non protégées de RECOVER (aucun coffre de la watch ne la
  sauvegarde), ni ne prend le « releasing » d'une homonyme.
- **Ce qui reste par nom** : les actions d'une VM partent au serveur par son nom (`/api/action/…/<vm>`), qu'il
  résout par nom ; une VM d'un autre abonnement n'a pas de bouton qui écrit (GRP1, OOR1), et le connecteur refuse
  tout autre abonnement (`_same_subscription`). Le mode d'autonomie, les exclusions, le coffre se lisent par nom,
  dans l'abonnement de la watch. **Une restauration en cours** (`restoreByVm`) et **les décisions** d'une VM
  (`_actionsCache`) se lisent par nom : jamais sur une tuile hors de portée (la relecture : son point pulsait vert,
  son badge RESTORING, sur une homonyme dont le fil de RECOVER est coupé), et une restauration qui donne son
  identifiant n'est montrée que sur sa VM. Une carte rangée par un simple nom va sur les tuiles de ce nom, comme
  avant.

Mesuré dans Chromium sans tête, sur le jeu d'exemple et une `vm-celebrimbor-bree` homonyme dans un abonnement Dev,
avec une isolation qui attend : deux tuiles, la Production sans carte, la Dev hors de portée avec la sienne ; sa
fenêtre n'ouvre que sa carte, celle de la Production n'a rien ; chaque identifiant de la page unique ; le dépliage
de l'une ne touche pas l'autre ; groupée par abonnement, chacune dans son couloir ; aucune erreur JS. Tests :
`tests/unit/test_console_tile_ids.py` ; mutants M7727–M7740 et M7781–M7788 (`scripts/mutants/TRID1.py`).

**Les finitions (OOR1, #1202, 25/11)**, les limites que la relecture de GRP1 a laissées, choisies par Jonathan :
- **Une carte en attente se juge par la tuile où elle s'affiche** (`_renderEscGroup(group, tile)`, `_heldWord(e,
  oor)`), comme ses boutons sont retirés : une carte rangée par un simple nom de VM disait « pending approval »
  sur une tuile hors de portée, à côté d'aucun bouton.
- **Sa fenêtre Cmd ne donne aucune commande qui agit** (`openCommandModal(escId, tileName)`, `_oorCommand`) :
  visée par son nom, `glorfindel isolate <vm>` atteindrait une VM de l'abonnement de la watch qui porte le même,
  ou serait refusée. Son acquittement seul, et pourquoi.
- **La barre « subscription unknown »** ne se dit qu'une fois `/api/config` lu sans abonnement, ou impossible à
  lire (`_cfgFailed`) — jamais avant sa première réponse. Mesuré : l'initialisation de la page attend déjà
  `/api/config`, sur main comme ici ; le clignotement que la relecture a vu n'est pas reproduit, la garde couvre
  tout dessin qui viendrait avant.
- **La préparation d'une VM d'un autre abonnement** (`/api/readiness`, `/api/activate`) : le refus du connecteur
  (`WrongSubscriptionError`, `_same_subscription`) était une erreur 500 ; c'est maintenant un **409** « out of
  reach, detect only », comme une VM ambiguë (`eregion_console/reach.py` lève `OutOfReach`, que le gestionnaire
  d'`AmbiguousVM` traduit), sans identifiant (le texte du refus nomme les deux abonnements en entier). La page lit
  `.error`, comme avant. Le test fige la vraie chaîne : le connecteur de production, le réseau coupé — la garde
  refuse avant tout appel. La cause est côté Glorfindel, et signalée : le contrôle
  `other_subscription` de `readiness.assess` lit `connector._subscription_id`, vide tant que les clients ne sont
  pas construits — il ne se déclenche jamais, et c'est la garde du connecteur qui lève.

Mesuré dans Chromium sans tête, sur le jeu de GRP1 (une VM Dev avec une isolation qui attend) : la carte et sa
fenêtre Cmd disent « out of reach: detect only », la commande est `glorfindel ack` seule ; aucune erreur JS.
La lecture de `/api/config` qui répond une erreur (un 401, un 500) n'est plus prise pour la configuration :
elle compte comme une lecture en échec. Tests : `tests/unit/test_console_oor.py` ; mutants M7717–M7725
(`scripts/mutants/OOR1.py`).

### La carte en tableau (TBL1, #1230, 26/11)

La pieuvre se croise dès sa deuxième rangée de tuiles (115 croisements avec 14 tuiles sur la maquette), et au
téléphone ses tuiles pleine largeur font 3,9 écrans à faire défiler pour 14 ressources. Jonathan a validé le tableau
sur la maquette (la ligne « TBL1 » des décisions), à condition que plusieurs lignes restent ouvertes à la fois.
- **La bascule** « VIEW · tiles · table » (« 360° · table » depuis OCT1), à gauche de « group by ». Le choix est gardé dans le navigateur
  (`glorfindel_infra_view`), comme le groupement. Sans choix, la vue à 360° sur un grand écran (SKY1), le tableau au
  téléphone (moins de 760 px), quelle que soit la taille du parc (Jonathan, 26/11 ; avant : au-delà de 8 ressources,
  ce qui faisait basculer la vue entre 8 et 9). Un stockage qui refuse : le choix tient le temps de la page. Le bouton garde
  le focus du clavier d'un rafraîchissement à l'autre, comme la ligne qu'on vient d'ouvrir.
- **Une ligne par tuile**, dans les files de « group by » (une file est un titre au-dessus de ses lignes) : son
  point, son nom, puis ses trois modules en pastilles — DETECT `watched`, `to judge` ou `a card` (une carte qui
  n'est pas une décision : un écart de posture, une quarantaine modifiée) ; PROTECT `ready`, `isolated`, `blocked`,
  `isolated · blocked` ou `to approve` (une action retenue ; à côté de ce qui est fait : `isolated · to approve`,
  jamais l'un caché par l'autre) ; RECOVER `protected`, `restoring`, ou `not read` quand
  l'inventaire des coffres n'est pas encore lu (jamais pris pour « aucun coffre ne la garde ») ; « — » là où le
  module n'atteint pas la tuile (hors de portée, une tuile à elle comme l'Entra ID, aucun coffre configuré). Le point
  dit le pire : rouge isolée, orange bloquée, vert qui pulse une restauration, violet une carte ou une action qui
  attend. Ce que la ligne dit est lu comme la tuile le lit (`_tileSummary` : ses cartes, ses états, un blocage de
  tout un sous-réseau sur la tuile de son NSG et non sur la VM, sa restauration) ; ce qu'elle en décide est dans
  `infra_table.js`, sans page ni requête. Une VM porte sa priorité près de son nom, ligne fermée comme ouverte
  (`ESSENTIAL`, `quiet`, comme sur sa tuile : CRT1), jamais hors de portée.
- **Une ligne ouverte montre la tuile entière, dépliée** (`_unfolded` : son mode, son Release, ses cartes, la
  condition de Jonathan), celle des tuiles (`_tileHtml`), avec ses boutons, sa garde hors de portée et ses fenêtres ;
  le pli de la tuile reste tel qu'il était. En ouvrir une ne referme aucune autre. Ce qui demande l'œil — une
  carte, une action à approuver, une isolation, un blocage, une restauration — s'ouvre seul ; une ligne que
  l'opérateur replie le reste d'un rafraîchissement à l'autre tant que son incident dure, et se rouvre au prochain
  incident après un retour au calme : un second incident pendant que le premier dure la laisse repliée, comme le
  dépliage d'une tuile (`_collapsedVms`). Les replis se règlent à chaque rafraîchissement, quelle que soit la vue
  (`_settleTable`). « ▾ Open all · ▸ Fold all » agissent sur les lignes montrées.
- **Les totaux filtrent** : « 1 to judge », « 1 to approve », « 1 isolated », « 2 blocked », « 1 restoring »,
  chacun un bouton qui ne garde que ses lignes, un second appui les rend toutes. Une VM isolée et bloquée compte dans
  les deux. Un total qui tombe à 0 n'a plus de bouton : son filtre s'efface, toutes les lignes reviennent (sinon il
  cachait tout, une VM isolée avec), et une liste vide porte « show all ».
- **Aucun fil** vers les lignes : les pastilles disent les modules. Les fils de Glorfindel vers ses backends, au-dessus
  du tableau, sont partis avec la vue en tuiles (OCT1) : les blocs des modules restent, sans fils.
- **Au téléphone**, une ligne fait 44 px, les modules deviennent trois points sous D, P, R — pleins quand quelque
  chose est en cours, cerclés au calme, effacés là où le module n'atteint pas —, les boutons de la barre font 44 px.
  Les blocs des modules restent au-dessus du tableau : ils portent des alertes (« DETECTION INERT ») que le tableau ne
  dit pas.

Mesuré dans Chromium sans tête, sur le jeu d'exemple (5 tuiles, une VM Dev avec une isolation qui attend), à
1600 × 1000 et à 390 × 844 : la ligne de la VM Dev ouverte seule, sa tuile entière dessous ; une seconde ligne ouverte
sans refermer la première ; « 1 to judge » ne garde que la VM Dev ; « Fold all » tient après un rafraîchissement ;
groupé par resource group, deux titres ; le choix retrouvé après un rechargement ; aucun fil vers une ligne, sept en
revenant aux tuiles ; une ligne de 44 px au téléphone ; rien ne déborde, aucune erreur JS. Tests :
`tests/unit/test_console_table.py`, qui exécute `infra_table.js` et ce que la page en tire (`_tileSummary`,
`_tableHtml`, `_tableRow`, `_settleTable`, `_unfolded`) ; mutants M7866–M7877 et M7916–M7920
(`scripts/mutants/TBL1.py`), dont M7866–M7867 pour les constats que la relecture de LANE1 a laissés.

### La vue à 360° (SKY1, #1236, 26/11)

Jonathan l'a travaillée sur une maquette animée (un parc de 20 VM, 3 workspaces, 3 coffres, un scénario d'incidents),
puis l'a voulue comme vue par défaut du grand écran (la ligne « SKY1 » des décisions). La bascule devient
« VIEW · 360° · tiles · table » (« 360° · table » depuis OCT1) ; sans choix, 360° sur un grand écran, le tableau au téléphone.
- **Glorfindel au centre, en un seul nœud** : son cercle en trois arcs — DETECT en haut, PROTECT à droite, RECOVER à
  gauche —, chacun nommé le long de son arc (lettre par lettre : aucun lien dans la page), le point blanc au milieu.
  Les cartes de la watch : des ondes rouges du point blanc jusqu'au bord du cercle, deux pour une carte, trois pour
  plus, et la phrase « ⚠ N cards of the watch » au-dessus (depuis SKY12, elle les nomme : « ⚠ the watch: logs silent » ;
  depuis SKY16, un bouton qui ouvre la fenêtre des cartes de la watch).
- **Les backends en satellites**, tirés de leur arc : les sources de journaux (`monitoring_backends`, en rouge un
  injoignable), **les NSG eux-mêmes** (`/api/nsgs` : ceux qui gouvernent une VM, nommés sans leur groupe ; la tuile d'un
  NSG rattachée par son identifiant — depuis SKY13, elle est ce satellite, plus une planète), les coffres. Leur taille suit ce
  qu'ils servent ; au-delà de six pour un module, les plus petits se regroupent en un « +N ». Côte à côte, ils se
  rangent comme se tiennent leurs tuiles, vues de leur arc (SKY20, #1893, Jonathan le 08/12 : « les fils sont
  croisés ») : l'angle moyen des corps qu'ils servent, celui de gauche à gauche. Un satellite qui ne sert aucun corps
  se range du côté que les lignes des autres laissent libre (SKY22, #2016, Jonathan le 16/12 : le workspace à gauche,
  ses fils par-dessus l'annuaire vers ses VM en bas à droite). Chaque tuile servie compte du côté de l'arc où elle se
  tient (le signe du sinus de son angle vu de l'arc), jamais la moyenne de son satellite : plus de tuiles du côté du
  bout, il va en tête ; sinon (plus de l'autre côté, autant de chaque, aucune), au bout, comme avant. Toujours au bout,
  un annuaire qui ne servait rien (« 0 watched ») poussait le workspace à l'autre bout, loin de tout ce qu'il sert.
  Avant, par taille : le workspace de la watch, qui sert presque tout, à gauche, celui d'un annuaire dédié
  (SKY12) à droite, au-dessus de leurs tuiles d'Entra ID dans l'autre sens — leurs deux fils se croisaient. Un ordre
  limite les croisements sans les interdire : un satellite qui sert les deux côtés des tuiles d'un autre croise ses
  fils, quel que soit l'ordre (SKY21). L'angle moyen est circulaire (deux tuiles à 170° et −170° se tiennent à 180°,
  pas à 0°), mesuré depuis l'arc du module et ramené dans ]−180°, 180°]. Le fil d'une isolation
  ou d'un blocage part du NSG qui gouverne la VM (le premier nommé quand elle en a deux) ; un NSG inconnu (l'inventaire
  pas lu) : le fil part de l'arc de PROTECT. Tests : `tests/unit/test_console_sky_wires.py` (le ciel de la capture, dans
  les deux sens ; depuis SKY21, un DETECT chargé, huit workspaces dont un « +N » de trois, par groupe et sans groupe :
  aucun fil de deux satellites ne se croise), `tests/unit/test_console_sky.py` (`facing` seul : son côté, le tour de
  ±180°, la moyenne circulaire ; depuis SKY22, celui qui ne sert rien : en tête, au bout, autant de chaque côté) ;
  mutants M6028–M6031 (`scripts/mutants/SKY20.py`), M6117, M6118 et M6120 (`scripts/mutants/SKY21.py`), M7582–M7584
  (`scripts/mutants/SKY22.py`).
- **L'infra en systèmes qui suivent « group by »** : un soleil par resource group ou par abonnement, ses ressources en
  planètes qui tournent lentement (un tour en 90 s), immobiles sous le pointeur et sous
  `prefers-reduced-motion` ; sans groupe, une étoile par ressource (la constellation). L'Entra ID, le plan de contrôle
  et la tuile d'un groupe, des corps seuls de la taille d'un soleil. Un secteur par abonnement, nommé comme ses files
  (SUBN1), celui du tenant en haut ; hors de portée, en pointillé. L'anneau d'un soleil prend la couleur du pire de ses
  planètes (retiré par SKY11, plus bas : plus d'anneau, le groupe est son soleil).
- **Un fil ne s'allume que lorsqu'il se passe quelque chose**, dans les couleurs de LEG1 : il coule en pointillé tant
  qu'un humain doit agir (une carte, une action à approuver), il est plein une fois fait (rouge isolée, orange
  bloquée), il pulse tant qu'une restauration dure. Hors de portée, DETECT seul. Un fil ne traverse jamais Glorfindel :
  chaque satellite a son orbite ; vers une planète, il va droit quand elle fait face, par le soleil quand elle est
  derrière, d'un seul arc (SKY11, plus bas : le fil entier d'un seul arc, son orbite une simple bosse). Les fils sont gardés d'une image à l'autre : leur mouvement ne repart pas.
- **Les gestes** : survoler une ressource allume ses fils, même calmes, et estompe le reste ; un soleil, le système
  (ses planètes grossissent sur place et prennent leur nom) ; un satellite, ce qu'il sert ; un arc, tout son module
  (vers un soleil, un seul fil par satellite, aussi épais que ce qu'il sert). Un clic épingle, un second relâche ; au
  clavier, Tab parcourt le ciel (un contour dit où l'on est), Entrée ou Espace épingle et relâche. Hors de portée, une
  ressource n'a ni NSG ni coffre de la watch (une homonyme d'un autre abonnement n'est jamais la VM de la watch) :
  PROTECT et RECOVER ne la servent pas.
- **Le panneau** à côté (une carte flottante depuis SKY4, voir plus bas) : la tuile elle-même, dépliée comme dans le tableau (`_unfolded`), avec ses boutons et sa
  garde hors de portée ; un système, un satellite, un module : ce qu'il sert ; au repos, les blocs des trois modules,
  leurs alertes comprises (« DETECTION INERT »). Au téléphone, le panneau passe sous le ciel. Il n'est réécrit que si
  ce qu'il dit a changé — son texte, ou ses gardes : la lecture seule (que les écritures soient bloquées, pas le
  motif : une file périmée dit son âge, nouveau à chaque rafraîchissement) et sa tuile passée hors de portée — ; pendant que l'opérateur est dans un de ses champs (un sélecteur ouvert, une note), il reste figé, sauf
  quand une garde change : il est alors réécrit et le champ perd la main, plutôt que de laisser un bouton qui écrit.
  Le focus d'un bouton (dans sa propre tuile), son défilement et celui de la liste des NSG sont rendus.
- **Le SVG est gardé d'un rendu à l'autre** : à chaque rafraîchissement, seuls la barre, le panneau et la légende sont
  refaits ; le ciel n'est reconstruit que si sa forme change (les tuiles, les files, les satellites).
- **La logique** est dans `eregion_console/static/infra_sky.js` (les corps, les secteurs, les satellites, les fils,
  les routes), sans page ni horloge ; le dessin dans `infra_sky_draw.js`, chaque attribut écrit par son nom, chaque
  texte par `textContent` ; ce que la page lui donne, `_skyModel` (la source de journaux d'une VM par la découverte,
  son NSG par l'inventaire, sans la casse ; son coffre seulement s'il la garde).

Mesuré dans Chromium sans tête, à 1600 × 1000 et à 390 × 844, sur le jeu d'exemple étendu par ses propres lectures
(deux workspaces, trois groupes, deux NSG, un coffre, une VM isolée et une bloquée) : la vue à 360° par défaut ; par
resource group, quatre soleils (Dev hors de portée, en pointillé) ; par abonnement, deux ; sans groupe, treize étoiles ;
cinq satellites ; le fil rouge de l'isolation part de nsg-web ; le SVG retrouvé, le même, après un rafraîchissement ;
au survol d'un soleil, son système ; au clic sur vm-web-03, sa tuile dépliée (ISOLATED, Release) ; aucun fil de la
pieuvre dessous ; au repos, le panneau pas réécrit d'un rafraîchissement à l'autre ; Entrée sur vm-web-05 l'épingle ;
rien ne déborde, aucune erreur JS. Tests : `tests/unit/test_console_sky.py` (dont `_skyPanel` sur un panneau à lui) ;
mutants M7900–M7915, M7927–M7934 et M7938–M7942 (`scripts/mutants/SKY1.py`).

**Le cœur de Glorfindel est la watch (SKY2, #1241, 26/11 ; l'en-tête ne la dit plus depuis HRT1, ci-dessous).** Jonathan : le point blanc au centre ne disait rien ; il
devient le pouls de la watch, avec son âge. Sa couleur est celle de la pastille de l'en-tête — vert tant qu'elle tourne,
orange en retard (stale), rouge arrêtée, gris inconnue —, et son âge s'écrit sous GLORFINDEL avec les mêmes mots
(« 12s ago », « stale · 3m ago », « stopped »). Une seule source pour l'en-tête et le 360° (`watchSaid`, console.js),
jamais deux qui se contredisent. La watch n'est lue que toutes les 15 s, mais son âge avance seconde par seconde
entre deux lectures, dans l'en-tête comme dans le ciel. À l'âge lu, le navigateur n'ajoute que le temps écoulé sur sa
propre horloge depuis la lecture : il ne compare jamais son horloge à celle du serveur. Passé le seuil du serveur
(90 s, `_heartbeat` dans `api.py`, la constante `WATCH_STALE_S` liée à lui par un test), une watch qui tournait se dit
en retard entre deux lectures, comme le serveur le dirait à la suivante. Une lecture en échec dit « watch unknown »,
en gris, jusqu'à la prochaine lecture réussie ; la page garde ce qui avait été lu (IDT1). À chaque nouveau battement
de la watch, le cœur bat une fois : le battement est celui du serveur (`since`, l'heure de son battement), jamais un
calcul du navigateur, et seule une watch qui tourne en a un. Rien sous `prefers-reduced-motion`, ni à la première
lecture. Les ondes rouges des cartes de la watch partent toujours de lui. Mesuré dans Chromium : le cœur vert,
« 21s ago » sous le nom, l'en-tête et le ciel qui avancent ensemble (à une seconde près, chacun à son tic). Tests :
`tests/unit/test_console_heart.py` (l'en-tête exécuté avec un `fetch` du test ; le 360° monté sur un DOM du test) ;
mutants M7960–M7974 (`scripts/mutants/SKY2.py`) ; M7610 d'IDT1 réancré sur la ligne qui garde le statut lu.

**Le survol et la sélection, justes (SKY3, #1246, 26/11).** Jonathan, sur Imladris : à peine entré dans le grand
cercle, tout se grisait ; et une sélection restait quand il cliquait ailleurs, dans le fil. Les causes, mesurées dans
Chromium sur le jeu d'exemple :
- **Le ciel lisait ce qui est sous le pointeur jusqu'à la page.** Pour savoir ce qu'on survole, il remontait au
  premier ancêtre qui porte `data-a`, `data-s`, `data-b` ou `data-m` ; or `<body>` porte un `data-m` à lui, l'onglet du
  téléphone (« judge »), posé aussi sur grand écran. Un endroit vide du ciel prenait le focus d'un module « judge »
  qui n'existe pas, et tout s'estompait. La recherche est bornée au ciel (`svg.contains`).
- **Un système répondait trop loin** : sur un disque transparent de 1,3 fois son orbite plus 14 px. Sa portée est
  son orbite, plus 6 px.
- **Le survol attend un peu** (140 ms) avant d'estomper le reste : le pointeur qui ne fait que passer, en entrant dans
  le ciel ou d'un corps au suivant, n'allume rien. Quitter le ciel est immédiat, le clavier et le clic aussi.
- **Une sélection se relâche** sur un clic hors du ciel et de son panneau (une fenêtre à part), et sur Échap, sauf
  quand une fenêtre est ouverte : son Échap est le sien. Le clic se lit sur le chemin de l'événement tel qu'il a été
  envoyé : un bouton du panneau, redessiné par son propre clic, reste du panneau.

Mesuré à la vraie souris : un endroit vide du ciel ne prend plus aucun focus (avant : `{m: 'judge'}`, 5 tuiles
estompées) ; une planète survolée, rien à 60 ms, son focus à 360 ms ; un clic dans le panneau garde la sélection, un
clic dans le fil la relâche, Échap aussi, sauf sous une fenêtre ouverte ; aucune erreur JS. Tests :
`tests/unit/test_console_sky_gestures.py` (le ciel monté sur un DOM et des minuteries du test, les gestes de la page
exécutés) ; mutants M7985–M7994 (`scripts/mutants/SKY3.py`).

**Les fils de la 360° suivent la légende (LEG2, #1244, 26/11).** La légende dit la règle de LEG1 : la couleur dit
l'action, le pointillé qui coule dit qu'un humain doit agir. La 360° dessinait toute attente en violet. Jonathan
(la ligne « LEG2 » des décisions) : elle suit la règle, dans un lot à part après OCT1.
- **Une attente dans la couleur de son action**, depuis le satellite qui agit : une détection à juger ou une règle
  proposée en bleu, depuis son workspace ; une isolation à approuver ou une vérification ratée en rouge, et un
  blocage en orange, depuis le NSG ; une restauration à approuver en vert, depuis le coffre (avant : en violet,
  depuis le NSG) ; une autre carte (un écart de posture, une quarantaine modifiée) en violet, depuis PROTECT.
- **Ce que la règle de LEG1 décide** : une action que Glorfindel a prise seul n'attend personne, aucun pointillé ;
  seul son fil plein se voit. Hors de portée, une carte n'est qu'une détection : en bleu, depuis son workspace, et
  rien de PROTECT ni de RECOVER (GRP1).
- **Le résumé d'une tuile** dit ce qui attend, par type (`w`, `_waitKind` dans glorfindel.js) ; `linesOf`
  (infra_sky.js) tire un fil par type, et le fil calme d'un backend s'efface sous un fil qui attend.
- **Le cœur d'une planète** est bleu quand seuls des verdicts attendent, la ligne « Dots » de la légende (« a
  verdict waits ») ; violet quand une autre carte attend. L'anneau du soleil suit (jusqu'à SKY11, qui l'a retiré : le
  cœur du soleil dit le groupe dans ce même code), et la pastille d'une tuile dans le panneau aussi.
- **Au téléphone**, la légende de la 360° dit ses lignes : la 360° y trace des fils. Celle du tableau n'en a pas
  (OCT1).
- **Un fil qui attend ne se perd jamais sous le fil fait de sa couleur** (la relecture) : une VM isolée dont la
  vérification a raté (un cas courant), ou bloquée avec un blocage à approuver, a deux fils rouges ou orange ; son
  trait est dans sa clé, et le fil qui attend court un pas à côté (`SHIFT.wait`). L'anneau d'un soleil, à rang égal,
  prenait une carte qui attend avant un verdict, quel que soit l'ordre des tuiles (retiré par SKY11 avec l'anneau).
- **Laissé pour plus tard** : le cœur d'une planète et le point de sa tuile divergent encore dans deux cas — une
  règle proposée (la planète bleue, la tuile `s-clean`) et une tuile hors de portée avec une carte d'isolation.

Mesuré dans Chromium sur le jeu d'exemple, une attente de chaque type : un fil rouge et un orange qui coulent depuis
nsg-web, un vert depuis le coffre, un violet depuis nsg-data, un bleu depuis le workspace vers Entra ID ; les fils
pleins d'une VM isolée et d'une bloquée inchangés ; aucune erreur JS. Tests : `tests/unit/test_console_sky.py` (les
fils et les tons, exécutés), `tests/unit/test_console_table.py` (`_waitKind`, le résumé),
`tests/unit/test_console_legend.py`, `tests/unit/test_console_sky_lines.py` (le ciel dessiné, monté sur un DOM du
test) ; mutants M7975–M7984 et M8014–M8017 (`scripts/mutants/LEG2.py`) ; ceux de SKY1, LEG1 et GRP1
réancrés sur les nouvelles lignes, LEG1 M7639 retiré (la légende de la 360° dit ses lignes au téléphone).

**La carte flottante et un centre qui suit le parc (SKY4, #1249, 26/11).** Jonathan, sur la maquette : le panneau à
droite prenait un tiers de la largeur ; la carte flottante au clic, et un centre qui suit la taille du parc (les deux
lignes « SKY4 » des décisions).
- **Au calme, la carte est fermée** : la 360° prend toute la largeur, et rien ne s'écrit. Chaque satellite dit sous
  son nom ce que le bloc de son module en dit : « 6 watched · 3 to judge » pour un workspace, « 5 governed · 2 acted
  on » pour un NSG, « 8 protected · 1 restoring » pour un coffre ; deux satellites côte à côte au-dessus de l'anneau
  (les workspaces de DETECT) écrivent chacun du sien. Ce qui ne peut pas attendre un clic, la détection inerte, se dit
  au-dessus du ciel (`_inertBanner`). Une ligne sous le ciel dit le geste.
- **Un clic l'ouvre** (une épingle ; le survol ne fait qu'éclairer) : la tuile elle-même, un système, un satellite, ou
  un module et son bloc entier (`_moduleBlocks` : l'alerte d'une détection inerte, les règles non liées, la liste
  des NSG…). Échap, son ✕ ou un clic ailleurs la ferment (SKY3) ; épinglée ou relâchée sous le pointeur, la page en
  est prévenue (le focus montré, lui, ne change pas). Ses règles sont celles du panneau : rien d'écrit hors de portée
  (`_dropWrites`), les gardes de lecture seule, aucune réécriture tant que rien ne change, rien sous un champ, le
  focus du clavier rendu dans sa tuile. Fermée de l'intérieur (son ✕, Échap), le focus du clavier revient sur ce qui
  était épinglé dans le ciel, jamais sur le corps de la page (la relecture).
- **Sa place** (`InfraSky.placeCard`) : douze places, autour de ce qui a été cliqué — à côté, dessus, dessous, à ses
  coins — et aux quatre coins du cadre, chacune tenue dans le cadre ; la meilleure est celle qui reste hors du disque
  de Glorfindel d'abord (selon combien elle y entrerait), hors de ce qui a été cliqué ensuite, la plus proche enfin.
  Elle suit les corps qui bougent, tenue dans ce qu'on voit du cadre : la fenêtre et la colonne qui défile
  (`#topo-graph`), jamais sous l'en-tête de la colonne ; replacée quand la colonne défile. **Quand aucune des douze
  places ne reste hors du disque** — un cadre étroit, un petit parc au centre agrandi —, elle se pose sous le cercle,
  comme au téléphone (`.docked`), et vient sous les yeux à son ouverture. Sa place se décide à l'ouverture (une
  nouvelle épingle aussi) et quand la largeur du cadre change, la carte mesurée flottante, jamais à la largeur du cadre
  (la seconde relecture : mesurée sous le cercle, elle n'en sortait plus). Mesuré sur 108 cibles (un satellite, une planète, une étoile, tous les 10°), le centre à son
  échelle (des anneaux de 72, 88 et 101) : dans des cadres de 1 336, 1 280 et 1 210 px (une carte de 360 × 420, et
  une haute de 700), toujours à côté, jamais sur le disque, jamais sur la cible, jamais hors du cadre ; dans des
  cadres de 900, 844 et 470 px, toujours sous le cercle. La règle de la maquette (à côté, côté extérieur, puis dessus
  ou dessous) entrait 18 fois dans le disque et couvrait 50 fois la cible ; la première règle de SKY4, mesurée avec un
  centre de taille fixe (l'erreur de son test), le couvrait encore sous 1 400 px de fenêtre — trouvé à la relecture.
  Dans la vraie page, groupée par resource group, chaque planète cliquée tour à tour, le défilement remis à 0 avant
  chaque clic (la planète amenée en vue au plus court). Deux jeux : le jeu d'exemple seul (`scripts/console_shots.py`,
  `SAMPLE` : 5 ressources, un anneau de 101), et le même augmenté par la mesure de 8 VM (5 dans rg-web, 3 dans
  rg-data), de 2 workspaces, de 2 NSG et d'un coffre, vm-web-03 isolée et vm-web-05 bloquée (13 ressources, un anneau
  de 89) :

  | Fenêtre (cadre) | 13 ressources : à côté / sous le cercle | 5 ressources |
  |---|---|---|
  | 1 600 × 1 000 (1 170) | 13 / 0 | 5 / 0 |
  | 1 440 × 900 (1 010) | 13 / 0 | 1 / 4 |
  | 1 336 × 768 (906) | 4 / 9 | 0 / 5 |
  | 1 280 × 800 (850) | 3 / 10 | 0 / 5 |

  Les mêmes nombres sur une page neuve à chaque clic (1 336 × 768). Aucune dans le disque, aucune sous le bas du
  cadre ; la colonne défilée (1 440 × 800), aucune sous son en-tête, son ✕ vu et cliquable ; posée sous le cercle à
  1 280, la fenêtre passée à 1 920, les suivantes de nouveau à côté ; flottante, sa classe jamais réécrite au repos
  (0 mutation en 12 s de rafraîchissements). Le cadre se lit après que la carte a quitté le cercle (la troisième
  relecture : lue avant, la carte suivante se plaçait sur le cadre plus haut qu'elle faisait, jusqu'à 120 px sous son
  bas). **Au téléphone**, elle se pose
  sous le cercle, pleine largeur (SKY5 : une feuille qui monte du bas, ci-dessous).
- **Le centre suit le parc** (`InfraSky.size`) : l'anneau de Glorfindel, son cœur et ses satellites à 140 % pour 5
  ressources ou moins, à la taille d'avant pour 25, à 80 % dès 35 ; un parc de 13 ressources, 124 %.
- **Laissé pour plus tard** : en vue groupée, la ligne de résumé d'un satellite peut passer sur une planète (son
  halo la garde lisible).
- Les limites connues de SKY3 : un clic dans les capacités d'un mode (`#cap-popover`) ne relâche rien, et son Échap
  est le sien ; Échap dans un champ de la carte aussi ; l'écoute du document passe par `_skyListen`, exécutée par la
  suite ; un focus sur aucun module ne casse rien (`Object.hasOwn`).

Mesuré dans Chromium sur le jeu d'exemple, à 1600 × 1000 et 390 × 844 : au repos, la carte fermée et rien d'écrit ;
les lignes des satellites ; une planète survolée puis cliquée, la carte ouverte à côté, hors du disque, sans la
couvrir ; Échap la ferme, le pointeur encore dessus ; l'arc DETECT ouvre son bloc ; le ✕ ferme ; au téléphone, la
carte sous le cercle ; rien ne déborde ; aucune erreur JS. Tests : `tests/unit/test_console_sky_card.py` (la place,
l'échelle, le dessin monté sur un DOM du test, la carte de la page), `tests/unit/test_console_sky.py` (la carte
fermée au repos, jamais ouverte par un survol), `tests/unit/test_console_sky_gestures.py` ; mutants M7995–M8013,
M8046–M8052, M8063–M8066 et M8075–M8076 (`scripts/mutants/SKY4.py`) ; SKY1 M7915 et SKY3 M7990–M7992 réancrés.

**Au téléphone, une feuille qui monte du bas ; des mots courts (SKY5, #1257, 27/11).** Jonathan, sur une maquette (les
deux lignes « SKY5 » des décisions) :
- **La tuile s'ouvre dans une feuille** qui monte du bas de l'écran, à mi-hauteur (55 %) : le ciel reste vu au-dessus,
  assombri. Tirée vers le haut, elle passe à 92 % (`InfraSky.SHEET_RESTS`) ; tirée vers le bas au-delà d'un tiers de
  sa mi-hauteur, ou d'un geste vif, elle se ferme et relâche sa sélection ; en deçà, elle revient au cran le plus proche
  (`InfraSky.sheetRest`). Sa tête entière se tire — la poignée, le nom de ce qu'elle montre (`_skyCardName`) —, sauf son
  ✕ (44 × 44 px, MOB5), sur 52 px ; son contenu défile à l'intérieur (`.sky-card-body`) sans jamais tirer la feuille ;
  réécrite à un rafraîchissement, elle garde où son contenu était lu. Un toucher sur le ciel
  assombri la ferme (`#sky-scrim`), ✕ et Échap aussi. À son ouverture, le focus du clavier va à son ✕ ; à sa fermeture
  depuis l'intérieur, il revient sur ce qui était épinglé (SKY4).
- **Sa hauteur est ce qu'on en voit** : 55 %, puis 92 % — jamais une feuille de 92 % poussée vers le bas, dont les
  dernières lignes resteraient sous l'écran (Jonathan l'a vu sur la première maquette : il ne voyait pas toute la tuile).
  Écrite en `dvh`, jamais en px (la relecture) : un écran qui raccourcit ou qui tourne la garde dedans, son ✕ à portée.
  La largeur d'un téléphone franchie (un téléphone tourné, une fenêtre rétrécie), la carte est replacée aussitôt, sur
  la nouvelle de la requête `(max-width: 759px)` elle-même, jamais au rendu suivant (la seconde relecture) : en
  paysage, sa hauteur lâchée, elle se pose comme au bureau ; revenue au téléphone, elle se tire de ce qu'elle montre
  (55 %), jamais de son ancien cran. Qui demande moins de mouvement (`prefers-reduced-motion`) la voit immobile : la règle est dans le bloc du
  téléphone, après sa transition (dans le bloc du mouvement, plus haut, elle perdait).
- **Les mots sous les satellites**, courts, comptent ce que comptent les blocs : « 8 VMs · 4 to judge » pour un
  workspace, « 13 VMs · 2 acted » pour un NSG, « 13 kept · 1 restoring » pour un coffre ; une VM comptée comme une VM,
  jamais une règle (Entra ID et la tuile d'un NSG à part ; un workspace sans VM dit « N watched »).
- **La ligne d'aide** dit au téléphone ce qui s'y passe : « Tap a planet, a satellite or an arc: its tile rises from the
  bottom · swipe it down to close » ; sur grand écran, celle de SKY4.
- Les règles de la carte restent : rien d'écrit hors de portée, les gardes de lecture seule, aucune réécriture au repos
  (la hauteur de la feuille ne s'écrit qu'à son ouverture et sous le doigt), le focus rendu. Au bureau, rien ne change :
  la carte flotte à côté de ce qui a été cliqué, sans tête — son ✕ flotte, la tuile dit son nom (la relecture : une tête
  de 23 px y nommait deux fois la même chose). Mesuré contre main : la tuile à 27 px du haut de la carte, le ✕ à 9 px du
  haut et 13 px du bord, la carte de 360 × 413, les mêmes.
- **Deux défauts vus par Jonathan sur Imladris (v0.6.12)**, corrigés avec : les satellites gardent leur écart de
  l'anneau (100) quand le centre grandit — mis à la même échelle (172 → 241 pour un petit parc), ils partaient vers
  l'orbite des systèmes et leurs mots passaient sous ses corps ; un parc comme Imladris, aucun texte de satellite ne
  croise plus un corps. Et le tableau ne remonte plus en haut à chaque rafraîchissement : le bouton « table » cliqué
  gardait le focus, et `renderInfra` le lui rendait par `focus()`, qui fait défiler jusqu'à lui ; rendu désormais avec
  `preventScroll` (le sélecteur, la vue, une ligne). Mesuré : `#topo-graph` défilé à 2 399 px y reste.

Mesuré dans Chromium, à 390 × 844 avec de vrais gestes tactiles, sur le jeu d'exemple augmenté (13 ressources) : la
feuille ouverte à 55 % (464 px), le ciel assombri, le focus sur son ✕ ; son contenu défilé jusqu'à sa dernière ligne
(810 px pour un écran de 844) ; un glissé du doigt sur le contenu le fait défiler, la feuille reste à 55 % ; la tête
tirée vers le haut, 92 % ; un peu vers le bas, lentement, elle revient à 92 % ; un geste vif vers le bas, fermée, le
focus revenu sur la planète ; un toucher sur le ciel, fermée ; Échap, fermée ; rien ne déborde ; au bureau, la carte
flottante comme avant ; aucune erreur JS. Après la relecture : ouverte à 92 % puis l'écran passé à 390 × 700, son bord
haut à 56 px ; à 55 % puis tournée en 667 × 375, à 169 px, son ✕ dans l'écran ; à 92 %, une largeur d'ordinateur, puis
le téléphone, un glissé de 10 px : 55 % ; sous `reduce`, sa transition à 0 s (0,26 s sinon). Après la seconde, sans
aucun rendu forcé entre les deux : à 92 %, tournée en 844 × 390, sa hauteur lâchée et la carte posée sous le cercle à
0,8 s ; revenue en 390 × 844, 55 %, et un glissé de 10 px y reste ; de même après 6 s en paysage. Tests :
`tests/unit/test_console_sky_sheet.py` (les crans, la feuille de la page sous un doigt du test, son ouverture, la tête,
son contenu qui ne la tire pas, son corps relu à la réécriture, le mouvement réduit, la ligne d'aide, le focus rendu sous
un espion de `focus()`), `tests/unit/test_console_sky.py` (les mots) ; mutants M8078–M8089, M8106–M8112, M8125 et M8128
(`scripts/mutants/SKY5.py`) ; SKY4 M8003 et M8004 réancrés.

**Sur ordinateur, les listes dans le ciel ; la bulle (SKY6, #1268, 27/11).** Jonathan, sur la maquette (privée, v26),
en éliminant les combinaisons une à une (les lignes « SKY6 » des décisions) :
- **La 360° n'a plus de colonne** (`body.sky-full`, `_skyFull()` : la vue 360° sur ordinateur, hors configuration). Les
  nœuds de la colonne (`#judge-head`, `#judge-list`, `#feed-head`, `#feed-list`) sont **déplacés** dans le ciel, jamais
  recopiés (`_skyFullOn`) : leurs identifiants, leurs écouteurs, le flux du fil, les cases de JUG3, sa barre et sa
  confirmation par règle les suivent ; ils reviennent dans la colonne pour le tableau (avant que son corps ne soit
  réécrit), le téléphone, la configuration. Le tableau et le téléphone ne changent pas : toutes les règles de SKY6 qui
  touchent un nœud de la page sont sous `body.sky-full`.
- **Le ciel tient dans la fenêtre** (le svg en « meet », son centre lu par sa matrice : `InfraSkyDraw.centre()`), et
  **les listes vont dans la place qu'il laisse** (`InfraSky.skyLists`, pur) : une marge assez large pour une colonne, le
  fil en haut à gauche, To judge en haut à droite, au bord, la légende en bas à gauche, aussi large que le cercle le
  permet (650 px sur un 24–27″, 1 100 sur un 34″) ; une boîte presque carrée (la moitié d'un 34″, un vertical partagé
  entre deux navigateurs), les trois dans les coins, chacun à la largeur que son coin laisse ; une boîte haute, le
  cercle en haut et les trois dessous. Jamais dans les étiquettes de l'orbite. La mise en page suit la fenêtre du
  navigateur, jamais l'écran ; un redimensionnement la refait, franchir la largeur d'un téléphone redessine l'infra.
- **To judge, dans le ciel, une ligne par carte** : sa tête (sa case, ce qu'elle recommande, quand) et ce sur quoi elle
  porte ; le reste dans la bulle de sa tuile. « select all », la barre et la confirmation restent celles de JUG3, au pied
  de ce qu'on voit. **La légende** se replie sur ses deux lignes de traits (WAITING, DONE), « more » contre son nom,
  retenu par navigateur. **« group by »** passe dans la ligne INFRASTRUCTURE (écrit seulement quand il change, le focus
  de son bouton gardé) ; **les bandeaux** (détection inerte, exclusions, audit) en haut du ciel, entre le fil et To judge
  — l'étiquette du secteur passe dessous quand il y en a (accepté par Jonathan).
- **La bulle** : un clic sur une ligne de To judge (`openJudgeCard`) ou du fil (`_feedLineClick`, par le nom de sa VM),
  ou sur une cible du ciel, épingle sa tuile (`InfraSkyDraw.pinTo`) et ouvre sa bulle à côté d'elle, du côté opposé au
  centre, à côté de son système entier pour une planète, hors des listes et jamais sur sa propre cible
  (`InfraSky.bubbleAt`) : aussi haute que son contenu, au plus 60 % du ciel, plus courte là où la place à côté de sa
  cible l'est (son contenu défile), dans toutes les dispositions (la seconde relecture : chargée de ses verdicts, elle
  se posait sur To judge ou sur le fil). Sans aucune place, même plus courte, une bulle cliquée prend la première place
  hors de sa cible, et peut alors couvrir une liste (mesuré à 1100 × 620, plus rien dès 1280 × 650) ; une bulle
  d'elle-même, elle, ne s'ouvre pas. Elle montre, sous son nom, « open its card ▸ » vers la carte de SKY4 ; son
  état ; ce qui y attend avec les boutons de la tuile elle-même (`_renderEscGroup`) ; ses cartes à juger, une acquittée
  aussi, avec tout ce que la liste en dit : l'IP qu'un blocage vise, son heure illisible, son exercice (sans lui, une
  carte d'exercice se jugerait « wrong » comme une fausse alerte), le verdict qu'un drill propose avec ses boutons à elle
  (`confirmProposedFromBubble`), leur explication, une note et leurs trois verdicts (le chemin de JUG1, `judgeCard` et sa
  propre note). Elle vient la première au clavier, avant les corps du dessin. Une
  ligne dont la carte n'est sur aucune tuile ouvre sa fenêtre, comme avant. Un satellite, un soleil ou un module ouvrent
  leur carte d'emblée. La bulle a les gardes de la carte : rien d'écrit hors de portée (`_dropWrites`), la lecture seule
  (`_applyReadOnlyGuards`), aucune réécriture au repos, le focus rendu à sa tuile quand on la ferme de l'intérieur
  (✕, Échap). La carte, ouverte, évite aussi les listes autant qu'elle le peut (une place sur une liste pèse moins que
  sur sa cible ; dans les coins d'une petite fenêtre, il n'en reste parfois pas d'autre) ; dans une fenêtre haute,
  toujours au-dessus des listes ; et elle ne se pose plus sous le cercle : le ciel remplit la fenêtre.
- **La bulle d'elle-même** (`_skyAsks`) : une carte à juger ou à approuver arrivée depuis le dessin précédent, de moins
  d'une minute à l'heure du serveur (`_state.now`, jamais celle du navigateur), ouvre la bulle de sa tuile une minute
  (`InfraSky.BUBBLE_MS`), gardée sous le pointeur, jamais quand quelque chose est épinglé ni sous une fenêtre ouverte ;
  les cartes du premier état lu ne sont pas des nouvelles, si jeunes soient-elles. Un clic l'épingle, Échap ou son ✕ la
  ferment. Sans place hors des listes, elle ne s'ouvre pas : la ligne du fil le dit.
- **Après la relecture**, les listes des coins ont une hauteur bornée : au-delà, leur contenu défile. Une liste qui
  atteint la hauteur du centre se tient à tout le rayon (plus de `NaN`), et se rétrécit jusqu'à sa largeur minimale
  avant d'être raccourcie. Replacées à chaque rafraîchissement, To judge et le fil gardent l'endroit où on les lisait.
  Quitter le ciel lâche leurs places (la légende d'un téléphone ne garde plus la largeur d'un ordinateur). Une ligne de
  To judge, dans un coin étroit, se coupe au lieu de déborder.

Mesuré dans Chromium, sur le jeu d'exemple augmenté, à 1900 × 960, 3440 × 1330, 1720 × 1330, 1080 × 1810, 1080 × 850 et
1100 × 760 : aucune liste sur le cercle ni sur une autre, rien hors de la fenêtre, la colonne de défilement sans
défilement (le ciel tient) ; la ligne d'une carte de `vm-web-02` ouvre sa bulle (« Block suspicious IP (80%) — pending
approval », ses boutons), « open its card ▸ » la carte, hors des listes, Échap la ferme ; une ligne du fil, la bulle de
sa VM ; une carte arrivée après le chargement, sa bulle d'elle-même, aucune pour les anciennes ; en lecture seule,
« Approve & execute » désactivé dans la bulle ; au repos, rien de réécrit dans la bulle pendant deux rafraîchissements
(sa place suit seulement sa planète qui s'ouvre) ; fermée de l'intérieur, le focus sur sa tuile ; la légende ouverte
sur ses cinq lignes, retenue ; le tableau et le téléphone avec leur colonne, comme avant ; aucune erreur JS. Après la
relecture : à 1280 × 1024, un fil de 52 lignes reste dans son coin, hors du cercle et de la légende ; à 1440 × 900,
To judge défilé à 300 px y reste après deux rafraîchissements ; à 900 × 1400, la bulle d'une tuile de six cartes à
juger, avec leurs verdicts, se tient au-dessus des listes, hors de sa tuile, et sa carte aussi ; un ordinateur puis
un téléphone, la légende sans place gardée. Tests :
`tests/unit/test_console_sky_lists.py` ; les tests de JUG3 inchangés ; mutants M8140–M8159, M8185–M8192 et
M8225–M8232 (`scripts/mutants/SKY6.py`) ; SKY4 M8001 et M8048 réancrés.

**La watch quitte l'en-tête (HRT1, #1272, 27/11).** Jonathan, une question à la fois : puisque le cœur de la 360° dit
la watch, allons-y franchement. L'en-tête commun (`console.js`) ne dit plus ni la watch ni le return channel ; il garde
la pastille du disjoncteur (MBV1) et l'horloge. La watch se dit là où Glorfindel est dessiné, sur chaque page : le cœur
de la 360° (SKY2), le nœud GLORFINDEL du tableau (`_agentWatch`), la ligne GLORFINDEL d'Overview (`watchLine`), la
carte GLORFINDEL de Dagorlad, la ligne GLORFINDEL de la vue Runs. Une seule lecture (`watchSaid`, toutes les 15 s, son
âge avançant seconde par seconde) : les places de texte la reçoivent à la même seconde (`Console.onWatch`,
`Console.paintWatch`, qui n'écrit ses mots et sa couleur que s'ils changent) ; une place qui vient après une lecture la
reçoit aussitôt ; le cœur de la 360°, lui, n'écoute pas `onWatch` : il relit `heartOf()` à chaque seconde de son
propre tic (`infra_sky_draw.js`), la même lecture par la même fonction. Un seul âge, un seul `since` du serveur, un
battement manqué vu partout pareil. Dagorlad ne tire plus l'âge de sa propre réponse : il dit celui de la console.

V1 se dit en tête là où sont les runs (`Console.gateSaid`) : quand la garde refuse un run, la tête de la carte
GLORFINDEL de Dagorlad dit « ● no live watch for a run » en rouge, puis sa raison dans les mots de `watch_gate`
(un battement trop vieux, non signé, une autre souscription), puis la watch et le return channel ; une watch vivante
derrière un run, la tête dit la watch. Le return channel se dit là où sont ses runs : la ligne CHANNELS d'Overview (son
« published beat », inchangée), la carte GLORFINDEL de Dagorlad et la ligne de la vue Runs (`Console.channelSaid`, les
mots que l'en-tête disait ; un âge qu'il n'a pas reçu se dit « age unknown », jamais « 0s » ni « NaNs ») ; la page
Glorfindel ne le dit plus. La vue Runs (`/dagorlad?view=runs`) a sa ligne GLORFINDEL en tête, au-dessus des
indicateurs, dans les mots de la carte du Board : V1 d'abord quand un run serait refusé, la watch, le return channel,
puis la raison ; lue de `/api/channel?gate=1` toutes les 30 s, comme le Board. La garde n'y est dite que demandée :
c'est une lecture fraîche du battement, sans cache, comme un run la fait (celle du board, sans compter le battement des
injecteurs) ; Overview, qui interroge la route pour sa ligne CHANNELS, ne la demande pas et ne paie que le battement
publié, en cache 20 s. Une lecture qui échoue se dit (« run gate unknown », « return channel unreadable »), et la
suivante redessine la ligne, même si sa réponse n'a pas changé. Un board en échec n'efface plus Glorfindel : sa carte
garde la watch et le return channel, V1 demandé alors seulement à `/api/channel?gate=1`, rien de ce que le board n'a
pas dit. Au téléphone, chaque place reste à la sienne : le cœur en 360°, le
nœud en tableau, la ligne d'Overview, la ligne de la vue Runs. Mesuré dans Chromium : l'en-tête sans la watch sur les
trois pages ; le tableau « ● watch · 17s ago », puis 19 s deux secondes plus tard ; le cœur, Overview et Dagorlad la
même lecture ; la vue Runs « GLORFINDEL ● watch · 16s ago ● return channel off » sur le jeu d'exemple, puis, la garde
refusant, « ● no live watch for a run » en rouge et la raison dessous, à 1 600 px comme à 390 px ; la carte de
Dagorlad, la garde refusant, sa tête rouge puis la raison, et, le board en 502, la carte gardée, la watch avançant ;
aucune erreur JS. Tests : `tests/unit/test_console_watch_places.py` (de vraies chaînes de `watch_gate.describe` et
`unsigned` ; les écritures d'une place comptées par des accesseurs), `tests/unit/test_console_heart.py` (une place qui
écoute au lieu de la pastille), `tests/unit/test_console_exercises.py` (la garde sur `/api/channel`, lue seulement
demandée, les lectures du vrai lecteur comptées) ; mutants M8175–M8182 et M8239–M8247 (`scripts/mutants/HRT1.py`).

**Le fil jusqu'à l'anneau ; sur un petit écran, le cercle à droite (SKY7, #1282, 27/11).** Jonathan, sur la 0.6.13
d'Imladris : dans une fenêtre de 1 430 × 1 129, le fil coupait le nom des VM (« vm… », « vm-celebrimbor… ») — ce qui
distingue bree de gondolin disparaissait. Mesuré : 308 px, quand une ligne en demande 421. Ce n'était pas l'anneau
dessiné qui le bridait : son coin se tenait loin du cercle des étiquettes les plus éloignées possibles (RL), au-delà de
l'arc ; sur un écran plus grand, une largeur fixe (330 px, ou la colonne). Ses choix, une question à la fois, le dernier
sur un prototype dans la console à sa taille de fenêtre :
- **« Jusqu'à l'anneau »** : le fil est aussi large que sa ligne la plus longue, mesurée entière (`_skyFeedWidths`),
  jamais plus étroit qu'avant, court de To judge (`InfraSky.skyLists`, troisième argument). Chaque ligne s'arrête à
  l'arc à sa propre hauteur (`InfraSky.lineRight`) : l'arc que le ciel dessine autour de ses secteurs (`InfraSky.arcR`,
  celui même du dessin), à 8 px, et les étiquettes du ciel qui sont à sa droite ; ce qui ne tient pas finit par
  l'ellipse du nom. Recalculé à chaque mise en place, à chaque ligne ajoutée (au prochain cadre, une fois) et au
  défilement (les lignes seules), écrit seulement quand cela change. La boîte du fil est découpée là où elle passerait
  l'arc (`InfraSky.arcClip`, un `clip-path`) : son fond et sa barre de défilement ne franchissent pas l'anneau. Le fil
  descend tant qu'une ligne garde son heure, son action et sa part ; au-delà, il défile ;
- **« Cercle à droite », « To judge, puis le fil »** : là où le cercle centré laisse moins de 300 px de chaque côté (les
  coins de SKY6 : 1 280 × 900, 1 430 × 1 129, 1 600 × 1 000, une moitié de 34″), le cercle se cale à droite
  (`xMaxYMid`) et la place des deux côtés passe à gauche : To judge en haut, le fil dessous, la légende en bas, chacun
  aussi large que le cercle le permet là où il est — To judge jusqu'à 440 px, comme sur les côtés (SKY24, #2151, 21/12 :
  il était tenu à 300 px, où la tête d'une carte, avec EXERCISE, DETECT ONLY et son heure, ne tenait plus : l'heure
  sortait de la liste, une barre pour la faire défiler de côté). Dans le ciel, la tête d'une carte reste sur sa ligne :
  le titre se coupe d'abord, puis l'heure (« … ») ; jamais la liste ne défile de côté (la tête coupée par un `overflow: clip`, jamais une boîte qui défile, 3 px au-delà de son bord : l'anneau de focus de sa case et du pli d'un groupe n'est jamais rogné, SUI6, #2166) ; les bandeaux à droite des listes de gauche — de To judge et du fil,
  plus large que lui : leur hauteur n'est jamais lue, ils ne passent jamais sur le fil. Sur les grands écrans
  (« sides ») et dans une fenêtre haute (« below »), la disposition ne change pas ; le fil s'y élargit comme partout ;
- **« le plus de lignes vues »** : le fil descend jusqu'à la légende, et le cercle se fait un peu plus petit s'il le faut
  — au plus 10 %, juste assez pour que 420 px, comptés du bord du ciel, marge de la liste comprise, restent libres à côté
  de sa plus grande largeur : un fil d'au plus 434 px environ (ses lignes, ses marges) y tient entier ; une ligne plus
  longue (une escalade, un nom long) y perd la fin de son nom. Le dessin suit : son `viewBox` grandit au-dessus et
  au-dessous (`padY`, `InfraSkyDraw.align`), le centre dessiné reste celui des listes. Les listes sont placées avant le
  dessin (la carte les évite) : l'alignement et les étiquettes que les lignes évitent sont relus une fois le ciel dessiné
  (`_skyDrawn`) — au premier dessin, comme après un autre « group by ». Hors du ciel (le tableau, un téléphone), le
  dessin reprend sa taille et son centre. La carte d'une tuile cherche aussi sa place sous et au-dessus de chaque liste (`InfraSky.placeCard`) : à
  1 280 × 900, elle couvrait la légende ; elle se met sous le fil ;
- **« Le nom entier partout »** (sur Imladris, la bulle du coffre disait « vm-celebrimbor-bree » à côté d'une étiquette
  « celebrimbor-bree ») : depuis SKY1, les étiquettes du ciel coupaient le « vm- » d'une VM — un choix de la session
  Console, jamais décidé ni écrit — et le fil allait faire de même. Un nom de VM est son nom Azure, celui que trouve le
  portail, partout : les étiquettes du ciel, le fil, la bulle, To judge, la carte ; deux VM « vm-bree » et « bree » ne
  sont jamais une seule étiquette.

En passant, un défaut de SKY6 : une ligne du fil, coupée à sa fin (`overflow: hidden`), pouvait rétrécir dans sa
colonne flex — 30 lignes faisaient 8 px chacune, les unes sur les autres, au lieu de défiler. Elles gardent leur
hauteur (`flex-shrink: 0`). Mesuré dans Chromium, avec les six lignes d'Imladris, leurs noms entiers (le fil à 422 px) :
à 1 430 × 1 129, le cercle 6 % plus petit, les six lignes entières à 92 px de l'arc (groupé ou non) ; 30 lignes, toutes
vues, toutes entières, le fil jusqu'à la légende ; à 1 280 × 900, le cercle tel quel, les six lignes à 63 px ; à
1 600 × 1 000, à 285 px ; sur
1 920 × 1 080 et un 34″ (« sides »), la disposition de SKY6, les six lignes entières ; une fenêtre haute : la
disposition de SKY6 ; le tableau et le téléphone inchangés (le nom entier, aucune largeur posée ; au téléphone, le
dessin à sa taille, centré) ; trois bandeaux hauts, à 1 430, 1 280 et 1 080 px de large, ni sur le fil ni sur To judge ;
le centre dessiné et celui des listes au pixel près, dès le premier dessin ; aucune ligne sur une étiquette ; aucune
erreur JS. Les bandeaux couvrent encore le nom d'un secteur en haut du ciel, comme depuis SKY6. Chromium mesure avec
DejaVu Sans Mono ; Windows prend Cascadia Code ou Consolas, plus étroites : la mesure est prudente. Les étiquettes d'une
planète qui tourne autour de son soleil sont lues à chaque mise en place, pas à chaque instant. Tests :
`tests/unit/test_console_sky_feed.py` ; `tests/unit/test_console_sky_lists.py` (ses voisins, les coins devenus la
gauche) ; mutants M8248–M8265 et M8296–M8298 (`scripts/mutants/SKY7.py`), dont M8256, une règle de la feuille de
style, attrapé en la lisant ; M8140, M8141 et M8143 (SKY6) réancrés sur la nouvelle disposition.

**Les trois vues dessinées pareil (SKY8, #1288, 27/11).** Jonathan, sur Imladris, en passant d'une vue à l'autre :
« none » dessinait l'anneau de ses secteurs un peu plus large (l'orbite RA + 56, 428, contre l'anneau des satellites
RS + 88, 424, dans les vues groupées) — le cercle d'une taille plus grand quand on changeait « group by » ; et en « none »,
Entra ID et le control plane, des tuiles à part, étaient des étoiles comme une VM, quand une vue groupée les dessine en
corps à part, 1,8 fois plus grands, avec leur halo. Un seul anneau désormais dans les trois vues (`InfraSky.arcR`, sans
argument), les noms des secteurs dessus (9 et 20 au-delà de l'arc) ; une tuile à part (`t.own`) à sa taille de vue
groupée dans les trois, et sa part du cercle comme là (1,5). Les listes du ciel (SKY7) lisent le même arc. Mesuré dans
Chromium : l'anneau à 530 px dans les trois vues sur un 34″ (535 en « none » avant), à 443 px dans les trois à 1 430 ×
1 129 ; aucune erreur JS. Le jeu d'exemple n'a pas de tuile à part : la taille d'Entra ID est mesurée par le dessin même,
dans les trois vues (`tests/unit/test_console_sky_views.py`). Mutants M8299–M8302 (`scripts/mutants/SKY8.py`).

**La tuile dépliée, lue du haut (SKY10, #1290, 27/11).** Jonathan, sur une carte d'Imladris dans le ciel : le mode dit deux
fois (la pastille, le menu MODE du bas), ESSENTIAL qu'on ne peut pas changer là où il est dit, les IP privées et publiques
deux fois, le backup tout en bas, « THE TILE » et un cadre qui n'apportent rien, la flèche ▾ qui ne replie plus rien
(`_unfolded` force le dépli dans le ciel). Sur une maquette (privée), une question à la fois, il a fixé la carte :
- **la priorité et le mode en haut**, en menus, à la place des deux pastilles (`_vmCtl`, `vm_card.js`) : le mode, son
  menu (`modeChange`, verrouillé sous des droits en lecture seule) et ce qu'il permet (ⓘ) ; la priorité, son menu en
  lecture seule jusqu'à CFG5 — elle s'écrit dans le fichier de configuration, la relâcher devra se confirmer (CFG1) —,
  ses mots au survol, et sur un téléphone, sans survol, sa ligne dessous ;
- **une grille** (`.vm-ckl`) : Group, Subscription, Resource id, sur toute la largeur, un clic copie la valeur
  (`copyAddr`), l'identifiant sur une ligne ; un trait ; puis Backup (ses points, le dernier, ↺, Snapshot), Compute,
  Detection (par quoi, son battement), NSG, chacun sa marque et son détail au survol, comme avant (`ACTION_GROUPS`) ;
  les mots longs d'un contrôle en échec sur deux lignes ;
- **le réseau résumé sur la ligne NSG** (`_vmNetSaid`) : les NSG comptés une fois, les cartes réseau, les IP, les
  partagés, une carte sans NSG, quand l'audit l'a lu ; « ▾ network » le déplie en tableau (`_vmNetTable`) : une carte
  réseau par ligne, son NSG et où il est posé (sur la carte, sur son sous-réseau, partagé), ses IP, un clic copie
  chacune (une IP publique non lue reste dite). Déplié au départ — Ctrl+F trouve une adresse dans la carte (IPS1) —,
  son repli gardé par VM d'un rendu à l'autre ; au-delà de cinq cartes réseau, il défile, ses titres gardés. Plus de
  bouton « rules » : au repos, la fenêtre de couverture ne disait que ce que dit le tableau ; celle d'une isolation ou
  d'un blocage (« N NICs ▸ ») reste. Le tableau nomme le NSG de chaque carte réseau tel que l'audit l'a lu, même quand
  le contrôle a échoué parce qu'une autre carte n'en a pas : la ligne NSG reste en échec, la carte sans NSG le dit en
  rouge (IPS2 ne nommait aucun NSG d'un contrôle en échec) ;
- **un trait, puis ce qui attend** sur la VM (un blocage, une isolation, une carte à juger ou à approuver) ;
- **dans le ciel, la tuile est la carte** : plus de « THE TILE », plus de cadre autour d'elle, sa croix dans son coin,
  pas de ▾. Un téléphone garde sa feuille.

La tuile repliée ne change pas (sa ligne d'IP pour Ctrl+F, son backup, ses marques) ; dépliée, c'est la même dans le
ciel et dans le tableau. Mesuré dans Chromium, à 1 430 × 1 129, sur le jeu d'exemple, ses audits munis d'une, deux
(une sans NSG), trois (une partagée) et sept cartes réseau : la carte du ciel de 293 à 393 px de haut, rien qui déborde
en largeur ; le tableau de sept cartes réseau défile (166 px), celui de moins non ; sa croix dans la tuile, la carte
sans cadre ; dans le tableau, la ▾ gardée ; le repli du réseau gardé après un rendu ; aucune erreur JS. Tests :
`tests/unit/test_console_vm_card.py` ; ceux d'IPS1, d'IPS2, de VMI1, de CRT1, de GRP1 et de la carte du ciel, sur la
nouvelle carte ; mutants M8304–M8315 (`scripts/mutants/SKY10.py`) ; M6435, M6438 (IPS1b), M6524, M6530 (IPS2b),
M6676–M6678, M6680 (VMI1) réancrés.

**Le résultat d'un jugement groupé s'en va (JUG4, #1298, 29/11).** Jonathan, sur Imladris, après plusieurs cartes
jugées d'un coup dans To judge, dans le ciel : leur résultat (« ✓ … right · acknowledged », carte par carte) couvrait les
autres cartes — SKY6 l'avait collé au pied de la liste, comme la barre et le résumé (`position: sticky`) —, et ne s'en
allait qu'au jugement suivant, à une case cochée ou au rechargement de la page. Son choix, « seul après 10 s,
toujours » : le résultat part seul après 10 s (`_BATCH_SHOWN_MS`, `_batchShow`), quoi qu'il dise — une carte non jugée
reste cochée dans la liste —, ou à sa croix (`closeBatchResult`) ; un minuteur n'efface que le résultat pour lequel il a
été posé, jamais celui d'un jugement plus récent. Dans la liste comme dans la fenêtre d'un groupe. Dans le ciel, le
résultat est dans le flux de la liste, comme dans la colonne ; la barre et le résumé restent au pied. Mesuré dans
Chromium, à 1 430 × 1 129, cinq cartes jugées dans le ciel : le résultat sous elles, aucune couverte, sa croix ;
parti seul après 10 s ; parti à la croix aussitôt ; aucune erreur JS. Tests : `tests/unit/test_console_batch_result.py` ;
mutants M8329–M8333 (`scripts/mutants/JUG4.py`).

**« to judge ▸ » dans les détails d'une tuile, dans le ciel aussi (JUG5, #1303, 29/11).** Jonathan, sur Imladris : dans la
fenêtre « Escalations — <VM> », le lien « to judge ▸ » d'une carte ne faisait rien dans le ciel. SKY6 avait fait d'une ligne
de To judge, dans le ciel, une ouverture de la bulle de sa tuile, à l'intérieur même de `openJudgeCard` : le lien des
détails, qui l'appelle aussi, ouvrait la bulle derrière la fenêtre. Une ligne de To judge a maintenant son action à elle
(`openJudgeLine` : dans le ciel, la bulle de sa tuile ; ailleurs, sa carte) ; `openJudgeCard` ouvre toujours la carte à
juger. Mesuré dans Chromium, dans le ciel et dans le tableau : le lien des détails ouvre « To judge — Isolate VM —
vm-dev-1 » et ses verdicts, aucune tuile épinglée ; une ligne de To judge, la bulle dans le ciel, sa carte dans le tableau ;
aucune erreur JS. Tests : `tests/unit/test_console_sky_lists.py`, `tests/unit/test_judge_console.py` ; mutants M8341–M8343
(`scripts/mutants/JUG5.py`) ; M4926 (JUG1) réancré.

**Les garde-fous, une section du ciel (GRD1, #1364, 30/11).** Jonathan, sur ses captures d'Imladris (v0.6.14 · 36f1d48) :
les deux bandeaux « Action breaker … armed » de DJA1, gris, toujours là, posés sur le haut du cercle (« TENANT »), et rien
ne disait ce que c'est. « Une section dédiée comme to judge et live feed, genre guardrails … des couleurs qui se voient et
surtout expliquer ce que c'est. » Sur une maquette, une question à la fois (les deux lignes « GRD1 » des décisions) :
- **La section GUARDRAILS** (`eregion_console/static/guardrails.js`, `_grSection`) : sa tête dit l'état d'un mot, en
  couleur — « all armed » en vert, « N near their limit » en orange, « N tripped » en rouge, « N unknown » en gris,
  « · N relaxed » ; « ⓘ what is this? » dit la différence avec le mode. Chaque ligne : son nom, son état, sa jauge, ce
  qu'elle fait en clair (un téléphone n'a pas de survol).
  - **Les disjoncteurs des actions** (DJA1, `breaker`) : réel et exercices, leurs 5 places ; orange à 3 sur 5 ; sauté,
    depuis quand, jusqu'à quand, combien de cartes retenues, ce qui est rendu, qu'il ressaute après 5 de plus ;
    illisible, tenu pour sauté. Sauté, un bouton « N cards held ▸ » ouvre To judge sur les cartes qu'il a retenues, celles
    de son enveloppe (`showHeld`, `_judgeShown` ; au téléphone, l'onglet To judge), « show all ✕ » les rend toutes ; le
    compte et le badge de To judge restent sur toute la liste.
  - **Le budget du modèle** (PRT2, `model_budget`, la nouvelle clé de `/api/state`) : la dépense du jour sur sa borne,
    par enveloppe, orange à 60 % ; épuisé, jusqu'à minuit UTC, un bouton vers sa carte. L'enveloppe réelle est sautée dès
    qu'un de ses seaux l'est (relecture de Driver) — `real/rest` (« ⛔ ORDINARIES SPENT · the graves keep their
    reserve »), `real/noncritical` (« ⛔ SPENT · ESSENTIALS KEPT »), `real` (« ⛔ SPENT ») —, à la plus ancienne heure ;
    un compte perdu, compté plein (`filled`), l'est aussi, et dit ; une borne de 0, épuisée. Les parts d'une VM
    (`real/vm/*`) ou d'une campagne (`exercise/run/*`) épuisées se comptent à part, en orange (« 2 VMS SPENT »),
    l'enveloppe encore armée. La watch écrit ses bornes dans son compte (`limits`,
    `glorfindel/model_budget.py` `_save`) ; la console les lit là, en lecture seule (`config_state.model_budget`),
    jamais dans son propre environnement : sans `limits`, « limit unknown » ; un compte absent, d'un autre jour ou
    illisible, « unknown », jamais « armed ».
  - **RELAXED BY YOU**, en jaune : les exceptions acceptées (PRT3, `gate` : chacune, sa règle, sa VM, son motif, jusqu'à
    quand ; ce qu'elles ont écarté ; celles proposées, à répondre) et les exclusions (CFG2, `exclusions` : ce que chaque
    VM ignore ; illisibles, dit). Une relaxation illisible se compte dans la tête (« · relaxed unknown », en gris) et
    dans le badge de l'onglet : ce que Glorfindel laisse passer n'est alors pas connu. Ce qu'elles ont écarté reste dit
    tant qu'il compte, la dernière exception partie.
- **Sa place** : sur un écran large, le coin bas droit, sous To judge (`InfraSky.skyLists`, `guard`), sa propre hauteur
  lue d'abord, To judge jusqu'à elle (SKY14, jamais sous 45 % du ciel ; une ligne ouverte au clic replace les listes
  aussitôt) ; sur un petit
  écran (le cercle à droite, SKY7), au-dessus de la légende — mesuré : entre To judge et le fil, comme la maquette, elle
  descendait le fil au plus large du cercle, où ses lignes perdaient leur heure, leur action et leur part (370 px d'une
  ligne gardés, 400 nécessaires) ; sous le cercle (une boîte haute), sous To judge à droite. Dans la vue tableau, dans la
  colonne, entre To judge et le fil. Au téléphone, son onglet, « Guardrails », son badge rouge quand un garde-fou saute.
- **Plus de bandeaux** du disjoncteur, de la porte (PRT3) ni d'`exceptions[]` illisible en haut du ciel ni au-dessus des
  tuiles : dits dans la section (`_breakerBand`, `_gateBand`, `_exclusionsBand` retirés). La détection inerte et l'audit
  non lu sont restés des bandeaux jusqu'à GRD2 (la santé de Glorfindel au centre, ci-dessous).
Mesuré dans Chromium à 1 900 × 1 000, 1 430 × 1 129, en tableau à 1 440 × 900 et au téléphone à 390 × 844 : la section
au calme puis un disjoncteur sauté (« 1 tripped » en rouge, le badge de l'onglet) ; aucune liste sur une autre, aucun
défilement horizontal, aucune erreur JS. Tests : `tests/unit/test_console_guardrails.py` (guardrails.js exécuté, la
lecture du compte), `tests/unit/test_model_budget.py` (les bornes écrites), les tests du ciel, du téléphone, du
disjoncteur et des exclusions qui lisaient les bandeaux ; mutants M8713–M8727, et M8741–M8744 pour la relecture
(`scripts/mutants/GRD1.py`) ; M6686, M8189, M8260, M8265 et M8296 réancrés.

**Un mode demandé à la watch, dit dès le clic (ACT1, #1377, 30/11).** Jonathan, sur Imladris : « Turn on autonomous
response » prend bien le clic, « par contre ça prend 2 ou 3 s avant que la modale se ferme […] il se demande s'il a bien
cliqué ». Un mode passe par la file signée (CFG5) : la console dépose la demande, la watch l'applique, la page suit son
reçu (`_settled`) ; pendant ce temps rien ne bougeait, et le bouton restait cliquable — un deuxième clic déposait une
deuxième demande. Le choix du mode d'une VM et le mode par défaut avaient le même silence. Sur une maquette (A le bouton
qui attend, B fermer tout de suite, C un toast seul, puis B+), retenu : **B+**, « ça permet à l'utilisateur de revenir sur
l'UI peu importe le temps que prendra l'action ».
- **Un seul chemin** (`_askMode`) pour l'activation, le mode d'une VM (`setAutonomyMode`) et le mode par défaut
  (`setDefaultMode`) : la demande notée en cours, un toast à l'instant (« ⏳ Turning on autonomous response for … — the
  watch applies it »), son reçu suivi, son résultat en toast (`_modeSaid`). L'état relu avant que la pastille parte :
  la tuile ne redit jamais l'ancien mode un instant.
- **La fenêtre d'activation se ferme au clic** (les réserves acceptées d'abord, comme avant).
- **La tuile le dit** : la pastille « ⏳ TURNING ON » (« SETTING HUMAN-ONLY » pour un mode) à la place du mode, sur la
  ligne repliée du tableau comme sur la tuile dépliée, son menu de mode verrouillé pendant ce temps.
- **Non appliquée** : le toast (6 s), et une ligne qui reste sur la tuile — « ✗ Not turned on (14:32:12 UTC) : <la raison
  du serveur> », « Review & turn on ▸ » pour une activation, ✕ pour la laisser — jusqu'à la demande suivante ; la ligne
  repliée porte « ✗ NOT TURNED ON », la raison dans son titre (une ligne est un bouton : rien à presser dedans). Le mode
  par défaut : son menu verrouillé pendant ce temps, puis rendu au vrai défaut, jamais au mode non appliqué, sa ligne
  à côté.
- **Une seule demande à la fois par VM** : un deuxième clic, ou la fenêtre rouverte depuis « ⏸ CONFIRM », le dit et
  n'envoie rien. La décision reste à la file signée : rien ne change côté watch.
Mesuré dans Chromium à 1 440 × 900, une file du test qui reçoit la demande en 2,5 s : la fenêtre fermée en moins de
150 ms, le toast à l'instant, la ligne « TURNING ON », un second essai qui n'envoie rien (une demande reçue) ; acceptée,
le toast de la watch et le mode ; refusée, « ✗ NOT TURNED ON » sur la ligne, la raison sur la tuile ouverte ; aucune
erreur JS. Tests : `tests/unit/test_console_mode_ask.py` ; mutants M8801–M8814 (`scripts/mutants/ACT1.py`) ; M7919
et M8306 réancrés.
- **Sans reçu n'est pas refusé** (ACT1b, #1381, relecture de Driver). Passé les 750 s du reçu (`_settled`, `timeout`),
  la watch peut encore appliquer la demande : elle reste en cours, verrouillée, sa pastille dit « ⏳ NO RECEIPT YET » (en
  orange, son titre : elle peut encore l'appliquer), un toast le dit une fois, et son reçu se lit encore toutes les 15 s
  jusqu'à ce qu'il vienne — jamais « ✗ NOT TURNED ON » pour un reçu qui tarde. Et la demande est libérée quoi qu'il
  lève (`finally`) : une peinture qui casse ne laisse plus la VM verrouillée jusqu'au rechargement — sa ligne le dit,
  « the page stopped before the watch answered — reload it to see the mode ». Mutants M8816–M8820
  (`scripts/mutants/ACT1b.py`) ; M8803–M8806 réancrés.

**Le groupe est son soleil, des fils d'un seul arc (SKY11, #1435, 01/12).** Jonathan, sur la 0.7.1 groupée par
resource group : « on parle bien ici du RG non ? pk c'est pas le même que celui tout en bas avec les 2 VMs ? » — la
carte posée sur le groupe faisait un second corps « rg-celebrimbor » à côté du soleil du même groupe ; puis « les
traits jaunes font un effet un poil bizarre », et « pk a-t-on besoin de mettre un anneau au soleil du coup ? ». Sur une
maquette en quatre versions (aujourd'hui et proposé côte à côte ; un cœur vert ou gris au repos), retenu :
- **Le groupe est son soleil** (`InfraSky.selfOf`, `self`) : groupé par resource group, la tuile du groupe ne fait plus
  de corps ; son fil va au soleil, sa bulle s'ouvre sur lui (épinglée depuis To judge ou le fil), le survol du soleil
  la compte. Un clic (ou Entrée) sur le soleil d'un groupe qui attend quelque chose épingle le groupe — sa bulle, ses
  boutons —, comme un clic sur son corps avant ; un groupe calme, la carte du système (la relecture de Driver : une
  carte à approuver sur le groupe ne s'atteignait plus depuis le ciel). Groupé par abonnement, ou sans groupe, ou un
  groupe sans VM : son corps seul reste, son fil et sa bulle avec lui.
- **Plus d'anneau** : les planètes disent leur état elles-mêmes ; le cœur et le halo du soleil disent le groupe dans le
  code de tout corps (vert au repos, bleu un verdict attend, violet une autre carte, grisé hors de portée), son nom
  dans la couleur du texte ; sa ligne compte ses VM en mots (`InfraSky.said`, « 4 resources · 1 to approve · 1 to judge
  · 1 with a card · the group: 1 to judge »), et la carte du système dit la même chose : ses ressources sans le groupe,
  le groupe à part. Le vert au repos gardé après avoir vu le gris : c'est la couleur de tout corps
  calme.
- **Les noms de DETECT écartés** : deux satellites en haut, leur nom ancré comme la ligne sous lui, l'un à gauche,
  l'autre à droite ; un seul en haut reste centré.
- **La bulle hors du disque** de Glorfindel (`InfraSky.bubbleAt`, `c.r`), comme la carte : au-dessus, en dessous ou
  vers l'extérieur ; sans place libre des deux (un système seul en haut du ciel, mesuré à 1 600 × 900), hors des listes
  d'abord (la relecture de SKY6, deux fois), le moins sur le disque ; elle reste dans la boîte et hors de sa cible. Au
  téléphone, pas de bulle : la feuille du bas, inchangée.
- **Des fils d'un seul arc** (`InfraSky.route`) : l'angle et le rayon bougent ensemble, une bosse par orbite (14, 3 par
  orbite, le pas de sa couleur) pour que deux satellites n'aient jamais la même trace ; jamais plus près du centre que
  ses deux bouts ; depuis l'anneau lui-même (une tuile sans satellite de son module, dit par sa source, jamais lu de
  son rayon : l'arrondi d'un satellite l'y mettait), il sort d'abord ; une cible proche (moins de 0,6 rad), une seule
  courbe, comme avant — elle peut descendre d'un ou deux pixels sous son plus petit bout : la règle « jamais plus près
  du centre » vaut pour l'arc.
- **La relecture de GRD3** (Driver) : une relaxation non lue, ou des exceptions avec une proposition à répondre, ont
  leur classe `relw` (jaune), que `_grLine` refuse en ligne compacte quoi que passe l'appelant.
Mesuré dans Chromium à 1 900 × 1 000, 1 430 × 1 129 et 390 × 844, groupé par resource group, par abonnement et sans
groupe, une carte posée sur le groupe : un seul corps et un soleil sans anneau groupé par resource group, le corps seul
ailleurs ; la bulle du groupe et d'une VM hors du disque et dans l'écran ; au téléphone, la carte du groupe dans la
feuille du bas ; aucun défilement horizontal, aucune erreur JS. Tests : `tests/unit/test_console_sky_sun.py`,
`tests/unit/test_console_sky_lines.py`, `tests/unit/test_console_guardrails.py` ; mutants M8994–M9001, M9004 et M9005
(`scripts/mutants/SKY11.py`) ; M8016 retiré (l'anneau), M7911 et M8145 réancrés.

**La page Glorfindel montrée (SITE1, #1438, 01/12).** Jonathan : « on pourrait aussi mettre un screen dans la doc
pour montrer à quoi ça ressemble » ; le site public et le README montraient encore la vue d'ensemble du 27/10,
d'avant le ciel. Retenu, à sa question : **des captures réelles**, rejouées par un script sur le jeu d'exemple, plutôt
qu'une page interactive (une copie de la console qui dériverait à chaque lot du ciel). `make console-shots` rend
`docs/images/glorfindel/` (`sky.webp`, `bubble.webp`, `phone.webp`) avec `scripts/console_shots_glorfindel.py` : la
console de Dagorlad sur le même jeu, sa watch munie des cartes de `tests/fixtures/glorfindel_cards.json` (une
isolation à approuver, un blocage fait seul à juger, un instantané à faible confiance, une détection sur le groupe, un
écart de posture), la watch comme elle tourne (son abonnement, son workspace, son budget du jour : ni bandeau, ni
DETECT inerte, ni « unknown » dans GUARDRAILS — la relecture de Driver) ; jamais un caractère dessiné en carré (le
script refuse de rendre sans police pour l'un d'eux) ; le site et le README montrent le ciel, le site aussi le
téléphone. Détail : `docs/dagorlad.md`,
« Les images ». Tests : `tests/unit/test_console_shots_glorfindel.py` ; mutants M9002–M9003 et M9015
(`scripts/mutants/SITE1.py`).

**Le NSG est son satellite (SKY13, #1483, 02/12).** Jonathan, sur Imladris en 0.7.3, groupé par resource group :
quatre cartes « NSG changed outside Glorfindel » (la règle `nsg-change-outside-glorfindel`) rangées sur
nsg-celebrimbor dessinaient le NSG deux fois — son satellite jaune de PROTECT (« 2 VMs · 2 acted ») et une planète
bleue près du soleil de rg-celebrimbor, qui portait les fils bleus des cartes à juger. Personne ne l'avait décidé :
SKY1 avait écrit la tuile d'un NSG en planète, rattachée à son satellite. Sur une maquette de captures réelles (un
prototype dans la console, le jeu d'exemple, aujourd'hui et proposé côte à côte), deux questions, les deux sur la
recommandation :
- **Un NSG, un seul corps** (`sat`, `InfraSky.satSelf`) : la page nomme le satellite qu'est la tuile d'un NSG — un NSG
  de l'inventaire qui gouverne une VM, à portée — ; `InfraSky.bodies` n'en fait ni planète ni étoile, dans les trois
  vues ; son fil, sa bulle et le focus du clavier vont au satellite (un clic sur une ligne de To judge l'y épingle). Un
  NSG que l'inventaire ne connaît pas (pas lu, ou qui ne gouverne aucune VM) ou hors de portée garde son corps, comme
  avant. Un groupe dont la seule autre tuile est le satellite d'un NSG n'a pas de soleil : son corps seul reste (un
  soleil est un groupe qui a une VM).
- **Son cœur** (question 1) : le cœur du satellite dit la carte du NSG dans le code de tout corps — bleu un verdict
  attend, violet une autre carte —, sa couleur de module au calme ; son anneau reste celui de PROTECT. Un « +N » dit
  celui de ses NSG qui demande le plus. Sa ligne dit ce qui attend sur le NSG lui-même, à part de ses VM : « 2 VMs ·
  1 acted · the NSG: 4 to judge » (ses cartes à juger comptées comme TO JUDGE et la bulle les comptent — une carte
  acquittée sans verdict y est, une carte jugée non acquittée non, une carte de posture jamais ; un blocage posé sur le
  NSG dit « the NSG: 1 blocked », jamais compté parmi les VM sur lesquelles il a agi : l'orange d'un blocage est celui
  de PROTECT au repos, son cœur ne le dit pas). Écartés : un halo
  bleu autour (un second cercle, comme l'anneau retiré du soleil), les mots seuls.
- **Le fil vers le satellite aussi** (question 2) : le fil de DETECT va à ce dont parle la carte, comme celui d'une
  carte de groupe va au soleil ; les VM que le NSG couvre gardent le leur (la même carte, AL1c). Jamais de fil du
  satellite vers lui-même : un blocage sur le NSG, sa ligne le dit (« the NSG: 1 blocked »). Écarté : vers les VM seules (une carte dont le NSG
  ne nomme aucune VM — VM non lues sur Azure — n'aurait plus de fil).
- **Le clic** : sur un satellite dont le NSG attend quelque chose, il épingle le NSG (sa bulle, sa carte, son Ack),
  comme le soleil d'un groupe (SKY11) ; un satellite calme ouvre sa carte, comme avant.
Inchangé : le tableau et sa tuile NSG (#248), To judge, la carte sur chaque VM que le NSG couvre. Limites : la ligne
du soleil d'un groupe dit toujours « the group: 1 to judge » quel que soit le nombre de ses cartes (SKY11 compte la
tuile) ; sans groupe, un fil peut passer sur la ligne sous un satellite, comme sous un soleil après SKY11. Mesuré dans
Chromium à 1 600 × 900 sur le jeu d'exemple, quatre cartes de la règle sur nsg-celebrimbor : un seul nœud, son cœur
bleu, son fil, sa bulle au clic, dans les trois vues ; aucune erreur JS. Tests : `tests/unit/test_console_sky_nsg.py` ;
mutants M9056–M9063, M9066 et M9067 (`scripts/mutants/SKY13.py`) ; M7900, M8994 et M8995 réancrés.

**Le bandeau de la watch, l'annuaire dédié, « à juger » partout (SKY12, #1456, 02/12).** Au banc le 01/12, pendant un
run du tenant de test, le bandeau disait « ⚠ 1 card of the watch » quand TO JUDGE montrait deux cartes de la règle
`entra-credential-added-dir-tenant`. La cause, établie par le code : deux listes sans rien en commun. Le bandeau compte
les cartes de la watch elle-même (`_isWatchCard` : aucune ressource — une table muette, le disjoncteur du modèle, la
perte d'un essentiel), toutes hors des décisions, donc jamais dans TO JUDGE ; une carte d'identité porte l'identifiant
de son identité (`entra:<type>:<oid>`, `detection_rules._signal`), jamais vide : elle est sur la tuile Entra ID et dans
TO JUDGE. Quelle carte de la watch occupait le bandeau ce jour-là, seule une lecture sur Imladris le dirait ; le lot
n'en dépend pas. Sur une maquette de captures réelles (un prototype dans la console, le jeu d'exemple), trois
questions, les trois sur la recommandation :
- **Le bandeau nomme ses cartes** (`_watchNames`) : la tête de leur titre, une fois chacune avec ×N (« logs silent ×2 ·
  action breaker tripped »), une carte sans titre par son type ; dans le ciel, « ⚠ the watch: logs silent » au-dessus
  de l'anneau (sans nom, le compte, jamais rien de perdu) ; sur le nœud GLORFINDEL, après le disjoncteur du modèle
  (« ⚡ MODEL BREAKER ×1 · the watch: logs silent »). Écarté : le compte seul, qu'on comparait à TO JUDGE.
- **Un annuaire dédié, sa tuile** (`_dedicatedOf`) : la carte d'identité d'une règle dont le backend est dédié (TEN3,
  l'annuaire d'un autre tenant ; `/api/config` le dit, `dedicated`, par le nom réservé) est sur « Entra ID — dir_tenant »,
  une tuile à elle dans le secteur TENANT, son fil depuis ce backend ; « Entra ID — identities » ne tient que les cartes
  de l'annuaire de la watch, et seule elle dit la santé de ses règles (IDT1). Écartés : la même tuile (les deux
  annuaires mêlés, le fil depuis le workspace de la watch pendant que dir_tenant disait « 0 watched »), TO JUDGE seule.
  Depuis SKY17 (#1857), la carte dit elle-même son annuaire, avant sa règle. C'est `identity_plan.tenant` (IR1ca) :
  le backend dédié où elle a été lue, ou "" pour l'annuaire de la watch. La tuile le lit même si la règle de la carte
  n'est pas dans la config, et même avant que `/api/config` soit lu. Le plan écrit ce nom en minuscules ; la tuile
  reprend le nom tel que la config l'écrit (casse et blancs ignorés), pour que la tuile et son satellite portent le
  même nom. La règle ne sert plus qu'aux cartes d'avant IR1ca, dont le plan ne dit pas de tenant.
- **« À juger », une seule définition** : une carte acquittée sans verdict attend encore le sien — TO JUDGE la garde, le
  ciel aussi. La page passe les cartes de TO JUDGE qui ne sont plus en attente (`judged`) à la carte des tuiles (la
  tuile d'un groupe, d'une identité, d'un NSG naît aussi d'elles) et au résumé de chaque tuile (`_tileSummary`, `ctx.judged`) :
  « to judge », en bleu (« a verdict waits », son fil depuis DETECT), jamais « to approve » (l'Ack a fermé l'approbation).
  Les couleurs, les lignes du ciel, le tableau et TO JUDGE comptent donc les mêmes cartes ; le cœur d'un satellite de NSG
  suit désormais la même définition que sa ligne (la nuance de la relecture de SKY13). Écarté : l'Ack qui retire la
  carte du ciel.
La relecture de Driver : la tuile de la watch ne dit jamais les règles de l'annuaire dédié — ni sa santé (un
`poll_error` du dédié la mettait en erreur), ni son bloc, ni le fait d'exister quand seule la règle dédiée tourne
(`_watchedRules` écarte un backend dédié, comme la fraîcheur des journaux de la watch) ; une carte exécutée seule et
acquittée ne tire aucun fil, comme en attente ; une carte que TO JUDGE a avant l'état (deux lectures, 30 s et 5 s) est
en attente, jamais dessinée acquittée (`judged` ne prend que les cartes dont le statut n'est plus `pending`).
Limites : la vue des tuiles d'avant (`_renderAssetNode`, `_renderNsgNode`) colore encore sa pastille par les cartes en
attente seules ; la fenêtre des cartes de la watch est inchangée. Mesuré dans Chromium à 1 600 × 900 sur le jeu
d'exemple (une table muette sur dir_tenant, deux cartes de l'annuaire de test dont une acquittée, « Azure role
assigned » acquittée sur le groupe) : le bandeau nommé, la tuile « Entra ID — dir_tenant » reliée à dir_tenant, le
soleil de rg-celebrimbor bleu (« the group: 1 to judge ») ; aucune erreur JS. Tests :
`tests/unit/test_console_sky_judged.py` ; mutants M9104–M9113, M9136 et M9137 (`scripts/mutants/SKY12.py`) ; M7912 et M7980
réancrés.

**Le texte des listes à la taille de l'écran (SKY15, #1846, 07/12).** Jonathan, sur un 34" (une fenêtre de 3 423 × 1 260) :
le texte des listes restait à 11 px, dans des colonnes de 440 px, avec 667 px de ciel vide entre To judge et le cercle.
Sur une maquette qui comparait des largeurs et des facteurs dans Chromium, il a retenu un lot, ×1,5 au plus, et des
colonnes qui suivent le texte (les options recommandées). Dans la disposition « sides » seulement, `InfraSky.listZoom`
donne un facteur à partir de la place à côté du cercle : 1 sous 440 px, puis la place ÷ 440, au centième, au plus
×1,5. La page le pose en `zoom` CSS sur les quatre listes (To judge, le fil, GUARDRAILS, la légende) ;
`InfraSky.skyLists` donne leurs largeurs à cette échelle (440 px, 1 100 px pour la légende, × le facteur, la place
restant leur borne ; GUARDRAILS garde la largeur de la colonne, son coin ne le rogne jamais : à côté du cercle, la place
dépasse toujours la colonne). Les places restent comptées en pixels de la boîte du ciel : la
page écrit largeurs et positions dans les pixels propres de la liste (÷ le facteur), lit les hauteurs telles que dessinées
(`getBoundingClientRect`), mesure les largeurs du fil à l'échelle (`_skyFeedWidths`), puis écrit la place de chaque ligne
et la découpe de l'arc dans les pixels de la liste (`_skyFeedLines`). La carte et la bulle évitent les listes telles que
dessinées, comme avant. Le facteur suit la fenêtre du navigateur, jamais l'écran : une fenêtre réduite revient à 1, puis
reprend son facteur quand on l'élargit. Le cercle à droite (SKY7), le dessous du cercle, le tableau et le téléphone
restent à 1 ; quitter le ciel lâche le zoom avec les places.

Mesuré dans Chromium, sur le jeu d'exemple et ses 14 cartes : un 34" (3 423 × 1 260, la boîte 3 399 × 1 158) à ×1,5,
les colonnes à 660 px, le texte de To judge et du fil à 16,5 px (15,3 pour les noms du cercle), 447 px entre To judge
et le cercle ; repliées, les six lignes vues ; le groupe de 8 déplié, 12 cartes sur 14 vues (14 avant, en 11 px) ; la
légende à 1 300 px, une ligne par rangée. En QHD (2 560 × 1 305) : ×1,3, les colonnes à 572 px, les 14 cartes vues, les
lignes du fil hors de l'arc. En 1 920 × 1 080 et 1 600 × 900 : 1, rien ne change. Une moitié de 34", le cercle à
droite : 1 ; élargie de nouveau, ×1,5. Aucune erreur JS. Limites : la bulle et la fenêtre details gardent leur taille
(SKY17 a tranché depuis : details prend le facteur, la bulle reste à ×1) ; le Ctrl + du navigateur s'ajoute au facteur. Tests :
`tests/unit/test_console_sky_lists.py`, `tests/unit/test_console_sky_feed.py` ; mutants M5526–M5532
(`scripts/mutants/SKY15.py`).

**Le texte des listes jamais plus grand que le cercle (SKY22, #2016, 16/12).** Jonathan, sur le 34" : « to judge et live
feed écrits trop gros […] ça fait tache comparé aux noms dans la constellation ». Le facteur de SKY15 suit la place à
côté du cercle, mais le cercle ne grandit qu'avec sa hauteur (son échelle `k`, la boîte ÷ 920 de haut). Sur un 34" la
place est large et la hauteur courte : ×1,5 pour les listes, ×1,26 pour les noms du cercle. `InfraSky.listZoom` prend
maintenant le plus petit des trois : ×1,5, la place ÷ 440, `k`. Mesuré par la fonction elle-même, aux tailles des
captures : le 34" (la boîte 3 400 × 1 158) à ×1,26, les colonnes à 554 px et le texte de To judge et du fil à 13,9 px
(16,5 avant) ; 3 416 × 1 234, ×1,34 ; 2 540 × 1 238, ×1,27 ; 1 900 × 1 158, 1 ; un 4K (3 840 × 1 800), ×1,5, comme
avant. La fenêtre details (SKY17) suit le même facteur. Rien ne change en FHD. Tests :
`tests/unit/test_console_sky_lists.py` ; mutant M7585 (`scripts/mutants/SKY22.py`), M5527 (SKY15) suivant la ligne.

**Les mots des satellites, details au facteur des listes (SKY17, #1857, 07/12).** Jonathan a demandé une maquette
de tout ce qui restait ouvert après SKY15. Il y a tranché trois points, chaque fois sur l'option recommandée. Un
quatrième, le tenant d'une carte (ci-dessus, SKY12), a suivi IR1ca sans question.
- **Les mots d'un satellite évitent le reste.** Au 34" (3 423 × 1 260, ×1,5) comme en FHD, la ligne du satellite NSG
  (« 2 VMs · the NSG: 2 to judge ») passait sous l'étoile « vm-sentinel ». Le nom et la ligne de chaque satellite
  ont maintenant quatre places, dans cet ordre (`InfraSky.labelPlaces`) : celle où le dessin les met, la même de
  l'autre côté de l'anneau, sous l'anneau, au-dessus. Ils prennent la première où ils ne touchent rien
  (`InfraSky.freePlace`, à 3 px près côte à côte, 1 px l'un sur l'autre). Ce qu'ils évitent forme une liste
  (`KEEP_CLEAR`) : les mots d'un soleil, une étoile avec son nom, l'anneau d'un satellite, et les mots d'un satellite
  déjà placé. Si aucune place n'est libre, ils restent où le dessin les met. Tout est mesuré à l'écran
  (`getBoundingClientRect`) à chaque dessin, après que les étoiles ont bougé : un ciel qui change peut faire changer
  une étiquette de côté. Une étiquette qui ne touche rien ne bouge pas. Un ciel caché ne mesure rien, donc rien ne
  bouge.
- **La fenêtre details au facteur des listes.** Dans le ciel, la fenêtre details d'une VM prend le zoom des listes
  (SKY15 : jusqu'à ×1,5 sur un grand écran, 1 en FHD). Sa hauteur reste bornée à 92vh de l'écran : la borne est
  divisée par le facteur (`_detailsZoom`). Depuis SKY23 (ci-dessous), elle le reprend à chaque redimensionnement.
  Les autres fenêtres ne changent pas, sauf celles qu'on ouvre depuis
  details (voir les limites ci-dessous). À la fermeture, la fenêtre revient
  à ×1 (`closeModal`), pour que la fenêtre suivante, une confirmation par exemple, ne garde pas ce zoom. La bulle
  reste à ×1 : mesuré sur la maquette, à ×1,25 ou ×1,5 elle ne tient plus à droite de la VM, passe dessous et ne montre
  que 1,5 à 2 de ses 4 entrées.
- **Les signaux non traités sur une ligne** dans To judge (voir JUG7 ci-dessus).

Mesuré sur la maquette : 1 chevauchement avant, 0 après, au 34" comme en FHD, et rien d'autre ne bouge. Limites :
- Une étiquette peut changer de côté quand le ciel change.
- La mesure voit ce que l'œil ne voit pas. Une étoile compte avec tout son groupe, y compris le nom d'une planète, à
  opacité 0 au repos. Et la mesure ne se refait qu'à chaque dessin (toutes les 5 s), pas pendant que les planètes
  tournent (90 s). Une sonde de la relecture (36 rafraîchissements sur 180 s, 12 VM par abonnement, mouvement actif)
  n'a trouvé ni chevauchement ni changement de côté.
- Une fenêtre ouverte depuis details (« 📋 Cmd », « ⚡ Review & turn on ») reprend la même `.modal` sans la fermer.
  Elle garde le facteur de details et sa borne jusqu'à sa fermeture, et les suit, depuis SKY23, quand la fenêtre du
  navigateur change de taille. Avant SKY17, elle héritait déjà de sa largeur.

Tests : `tests/unit/test_console_sky_labels.py` (le dessin exécuté sur un DOM qui mesure ; une foule de trois VM,
plusieurs satellites par module, tient les anneaux et les mots des satellites entre eux),
`tests/unit/test_console_judge_group.py`, `tests/unit/test_console_sky_judged.py` ; mutants M5552–M5559 et
M5603–M5604 (`scripts/mutants/SKY17.py`).

**La fenêtre details suit la fenêtre du navigateur (SKY23, #2023, 16/12).** Jonathan, deux captures, la fenêtre
details ouverte pendant un passage du 34" au demi-écran puis retour : « pas de rescaling des modales ? ». Elle ne lisait
le facteur des listes qu'à son ouverture (`showEscModal`). Ouverte à ×1,5 sur le 34" puis passée en demi-écran, elle
gardait ×1,5 et couvrait tout ; ouverte à 1 en demi-écran, elle restait petite sur le 34". Et le redimensionnement
sortait tout de suite hors du ciel plein.
- **À chaque redimensionnement**, la fenêtre details ouverte reprend le facteur des listes, sa borne de 92vh avec
  (`_detailsRezoom`, appelée par le gestionnaire de resize, ciel plein ou non). Hors du ciel plein, 1. Les listes,
  elles, ne se replacent toujours que dans le ciel plein, et d'abord : leur facteur (`_skyLayout.zoom`) n'est
  recalculé que par `_skyLists`, et details le lit ensuite.
- **Seule details suit.** `_detailsZoom` marque la fenêtre (`data-lists`), `closeModal` retire la marque. Une fenêtre
  fermée, ou qui n'a jamais pris le facteur des listes (une confirmation depuis le tableau), ne change pas. Une fenêtre
  ouverte depuis details reprend la même `.modal`, marque comprise : elle suit aussi (limites de SKY17, ci-dessus).

Mesuré dans Chromium, sur le jeu d'exemple, details de vm-celebrimbor-gondolin ouverte : au 34" (3 423 × 1 260) ×1,5,
872 px de haut ; en demi-écran (1 711 × 1 260) 1, 586 px ; de retour au 34", ×1,5 ; en 1 920 × 1 080, 1 ; à 700 px de
large, hors du ciel plein, 1. Avant, ouverte au même 34", elle gardait son facteur d'ouverture à chacune de ces tailles.
Fermée, puis au 34", aucun zoom. Aucune erreur JS. Tests : `tests/unit/test_console_sky_labels.py` (la fenêtre au fil
des tailles ; le gestionnaire de resize lui-même, hors du ciel plein et dedans, les listes avant details) ; mutants M7949–M7952 et
M7956 (`scripts/mutants/SKY23.py`).

**Rien du ciel sous une liste (SKY25, #2189, 23/12).** Jonathan, sur Imladris en demi-écran vertical : « le nom à
rallonge […] bien long et droit qui passe sous live feed et live feed qui passe sur […] SEEN, OUT OF REACH ». Le groupe
d'un exercice, hors d'atteinte, avait un nom de 43 lettres. Son secteur venait au bout du cercle, à gauche, sous le
fil, et son workspace se tenait à droite : la ligne traversait le ciel. Le ciel ne savait pas où étaient les listes.
- **La page dit au ciel où sont ses listes** (`keepOff` du modèle : `_skyKeepOff`, les rects du fil, de To judge, de la
  légende et de GUARDRAILS visibles). Le ciel les ramène dans ses unités (la matrice du svg défaite, `keepNow`), avec
  le bord de sa propre boîte. Le fil couché le long de l'arc (SKY13) n'est coupé qu'au-dehors du disque de l'arc :
  dedans, le ciel se voit. Il les relit à chaque `align` (la page place ses listes, puis aligne le dessin), avant que
  le fil ne lise les noms.
- **Le secteur hors d'atteinte, du côté de ses workspaces.** Il n'a que des lignes de DETECT. Chacune de ses tuiles
  compte le côté de son workspace sur l'arc de DETECT (`reachSides`). Plus à droite : il vient juste après le tenant ;
  sinon au bout, juste avant lui, comme avant (`layout`, son paramètre `sides`). Déplacé, il peut faire tourner les
  workspaces (`facing` les range comme se tiennent leurs tuiles) : le ciel le place une seconde fois, garde l'autre
  côté s'il tient, sinon le premier choix. Tout ce qui suit dans le cercle glisse d'autant.
- **Le nom d'une étoile seule** passe de l'autre côté quand il en garde plus là, sans tomber sur un autre nom, un
  satellite ou ses mots, ni sur la figure de Glorfindel (son disque, DETECT · PROTECT · RECOVER, la ligne de la
  watch). Passé de l'autre côté, il est coupé avant eux comme avant une liste : la relecture l'a trouvé entier sur la
  ligne de la watch. S'il ne tient d'aucun côté, il est coupé à la place qu'il a, sa fin en « … » (`fitName`). C'est
  un repli sur SKY7 (« le nom entier partout ») : la seule autre issue était de le laisser sous la liste. Une planète,
  le nom d'un soleil et sa ligne de compte ne tournent pas : ils se coupent à leur place. Chacun garde son nom entier
  au survol (`<title>`) ; un soleil, son nom et sa ligne.
- **Les mots d'un secteur** se posent au plus près de son milieu, là où aucune lettre n'est sous une liste, sur un
  nom qui ne bouge pas, sur la figure de Glorfindel ni sur les mots d'un secteur déjà posé (`ringFit` : `ringPlace`
  sur le nom entier, une lettre à la fois, dans le secteur et la moitié des écarts à côté ; sans place, une lettre de
  moins, sa fin en « … »). Sans place même pour deux lettres, rien n'est écrit. Le nom reste entier au survol de ses
  lettres et de son arc : un trait que l'œil ne voit pas, de 14 unités, porte son `<title>`. La seconde relecture a
  trouvé un secteur sans lettres, dont le nom n'était alors nulle part. Rien n'est jamais sous une liste ni sur un
  autre. Le premier secteur posé garde son nom entier s'il a la place, même plus long que son arc : ses voisins se
  coupent avant lui. La coupe prend la fin, comme partout dans le ciel : sur un secteur hors d'atteinte, « seen, out
  of reach » part avant le nom de l'abonnement. L'arc gris en pointillés dit encore « hors d'atteinte », et le survol
  dit tout. Avant la relecture, deux secteurs voisins pouvaient se poser l'un sur
  l'autre (3 à 6 fois en vue « none », de 24 à 40 VM).

Limite, en vue « none » : le côté d'un workspace dépend de toutes ses étoiles, et déplacer le secteur fait basculer
law-bench de l'autre côté. Sur le jeu d'exemple, les deux échangent leurs côtés à chaque passe, sans point fixe ; le
ciel garde le premier choix, et le secteur peut rester loin de son workspace. Mesuré dans Chromium, sur le ciel réel de
la console et un jeu proche de la capture (un groupe hors d'atteinte au nom de 43 lettres), au demi-écran vertical
(1 700 × 1 250) et au 34" (3 400 × 1 158), par groupe et sans groupe, de 3 à 40 VM : aucun texte sous une liste,
aucun hors de la vue, aucun mot de secteur sur un autre. Avant, au demi-écran, le nom passait sous le fil dans les
deux vues. Restent, comme sur main, deux étoiles voisines au bas d'un anneau dense, chacune de son côté : sur notre
jeu, une fois à 30 VM et une fois à 40 VM, et sur main, deux fois à 40. Le modèle synthétique de la relecture en
trouve aussi une à 30 VM, sur main comme sur la branche. Reste aussi une planète qui croise un satellite à un
instant de sa course. Tests :
`tests/unit/test_console_sky_reach.py` (`fitName` au bord, devant une liste, autour du disque de l'arc ; `ringPlace` ;
`reachSides` ; `layout` et ses côtés ; le dessin mesuré, la moitié droite couverte ; le nom d'une étoile seule qui
tourne, coupé avant la ligne de la watch ; aucun nom sur un satellite ; `ringFit` ; huit secteurs dont aucun nom
n'est sur un autre ; un secteur sans lettres, son nom sur son arc ; `align` qui relit les listes ; `_skyKeepOff` de
la page), `test_console_sky_sun.py` (le survol d'un soleil) ; mutants M10047–M10055 (`scripts/mutants/SKY25.py`).

**Les cartes de la watch depuis le ciel, la santé d'une tuile surveillée (SKY16, #1854, 07/12).** Au banc le 07/12,
la watch disait AADServicePrincipalSignInLogs muette (sa carte `logs_silent`) et la tuile « Entra ID — identities » du
ciel restait verte. L'erreur venait de la page : le ciel tirait la couleur d'une tuile de ses cartes seules, sans
jamais lire la santé qu'IDT1 donne au point du tableau. Jonathan a retenu « le libellé et le cœur » (l'option
recommandée).
- **Les mots de la watch sont un bouton.** « ⚠ the watch: logs silent », au-dessus du centre, ouvre la fenêtre des
  cartes de la watch (`openWatchCards`, celle de MBV1) au clic, à Entrée ou à Espace, sans jamais épingler ; il porte
  `role="button"` et une `aria-label`. Sans carte, ni mots ni cible. Les mots d'un satellite les évitent
  (`KEEP_CLEAR`, SKY17).
- **La fiche du cœur nomme les cartes de la watch** : « the watch: N card(s) » sur sa ligne, puis chacune par son nom
  sous « the watch's cards » (le début de son titre ; celles du même nom une seule fois, avec leur nombre : « ⚠ logs
  silent ×2 », comme les mots au-dessus du centre), et un bouton qui ouvre leur fenêtre.
- **Le cœur d'une tuile surveillée dit sa santé d'abord** (Entra ID, le plan de contrôle) : gris des journaux muets,
  rouge une lecture en erreur, puis la couleur de ses cartes. Le ciel et le point du tableau lisent la même santé
  (`_tileHealth`, qui rend celle d'IDT1, `_watchedHealth`). La bulle d'une telle tuile dit sa raison (« ⚠ » muette,
  « ✗ » en erreur), jamais « nothing waits here ». Une tuile fraîche ne change pas.

Tests : `tests/unit/test_console_sky_watch.py` (le dessin et la page exécutés ; depuis SKY18, #1888, le cœur du ciel
et le point du tableau lus d'un même état, par le vrai `_tileHealth` à travers `_skyModel` et `_renderNsgNode` ; depuis
SKY19, #1891, une règle d'Entra ID liée à aucun backend : sa tuile, appelée par une carte, ne dit jamais la santé de la
watch, ses journaux muets ou non — un état de passage, la watch ne lisant pas les tables d'une telle règle) ;
mutants M5547–M5551 (`scripts/mutants/SKY16.py`).

**GUARDRAILS compact au repos (GRD3, #1432, 01/12).** Jonathan, sur la 0.7.1 à 1 430 × 1 120 : la section n'avait
qu'environ 200 px au-dessus de la légende, chaque ligne y disait toujours ce qu'elle fait, et les deux budgets
passaient sous un défilement. Sur une maquette (aujourd'hui et compact, côte à côte, cinq cas), retenu : compact.
- **Une ligne au repos** (`_grLine`, `short`) : un garde-fou vert, ou une relaxation lue sans proposition à répondre,
  est un `<details>` : son nom, sa jauge et un nombre (« 1/5 », « $1.90 », « $0.53 · ? » sans borne), son état ; un
  clic, ou Entrée, ouvre ce qu'il compte et ce qu'il fait, avec les mêmes mots qu'avant.
- **Jamais caché** : une ligne qui n'est plus verte (près de sa limite, sautée, inconnue, illisible, une relaxation non
  lue ou une proposition à répondre) est écrite ouverte, comme avant, son détail et son bouton — décidé dans `_grLine`
  par sa classe (`relw` pour une relaxation non lue ou en attente, depuis SKY11, la relecture de Driver), quoi que passe
  l'appelant en `short` (la borne de Driver : un garde-fou déclenché ne se cache jamais derrière un clic).
- **Une ligne ouverte par l'opérateur le reste** d'un rafraîchissement à l'autre (`renderGuardrails`, par son nom).
Mesuré dans Chromium à 1 900 × 1 000, 1 430 × 1 129 et 390 × 844 : au calme, les quatre garde-fous en 124 px, sans
défilement, aucun compte coupé (sa jauge plus fine dans une ligne) ; un disjoncteur sauté, ouvert en tête. Tests :
`tests/unit/test_console_guardrails.py` ; mutants M8989–M8993 (`scripts/mutants/GRD3.py`) ; M8714 réancré.

**La santé de Glorfindel au centre du ciel (GRD2, #1365, 30/11).** Jonathan, sur les maquettes de GRD1 : la détection
inerte et l'audit non lu « concernent Glorfindel, donc ça devrait aller au centre » ; quatre propositions (A l'anneau
orange, B l'arc concerné, C le halo, D la pastille), puis, retenu : **E1 au repos, E′ au clic**. Et, à sa question « le
module ou le nœud ? » : au centre, les défauts de Glorfindel lui-même ; sur un satellite, ceux d'une source.
- **Les défauts** (`_glorfindelFaults`) : la **détection inerte** touche DETECT, sa raison dite par le serveur
  (`detection.inert_reason`, `detection_rules.inert_reason`) — aucun backend dans `monitoring_backends`, aucune règle
  chargée (chacune `enabled: false` dans le fichier, ou dans le `disable` de sa couche), ou aucune règle qui atteint un
  backend. Jamais devinée par la page depuis `enabled` (relecture de Driver) : le chargeur éteint une règle
  `azure_monitor` dont le backend ne résout aucun workspace, et une règle éteinte dans le fichier n'est pas chargée —
  une règle chargée et éteinte n'est donc jamais une règle à rallumer. Chaque « To fix » nomme les clés de la config
  telles qu'elle les lit (`monitoring_backends`, une section de premier niveau : une clé inconnue est refusée). L'**audit
  de préparation non lu** (le dernier bon gardé, sa lecture qui échoue ; ou jamais lu) touche PROTECT et RECOVER, leurs
  contrôles et leurs adresses. Leur « depuis » : quand cette page les a vus la première fois — le serveur ne date ni
  l'un ni l'autre ; dit « seen by this page since ».
- **E1, au repos** (`infra_sky_draw.js`, `faults`) : l'arc de chaque module touché en pointillé, dans sa propre couleur ;
  une pastille orange « ⚠N » sur le cœur, qui compte les défauts (pas les arcs : l'audit en touche deux).
- **E′, au clic** sur la pastille ou sur un arc touché (la carte épinglée) : la pastille part ; l'étiquette de DETECT
  devient « DETECT · ⚠ inert, no backend », sur une ligne, à sa place (« ça fait 2 textes pour la même source ») ;
  PROTECT et RECOVER gardent leur nom courbe, leur défaut à côté, vers l'extérieur — mesuré : centré sous le nom, il
  en croisait les lettres. La carte : celle du module touché, son défaut d'abord (quoi, depuis quand, comment réparer),
  pour DETECT ses backends, ses règles, sa dernière interrogation et ce qu'il atteint ; deux modules touchés (deux
  défauts, ou l'audit seul), celle du centre, qui les liste avec le battement de la watch. Un clic encore, Échap ou ✕ :
  E1.
- **Le cœur** garde sa couleur : la watch qui bat (SKY2), jamais celle d'un défaut. **Un workspace muet** (LOGF1) ou
  injoignable se dit sur son satellite (son anneau rouge), jamais au centre.
- **Plus aucun bandeau sur le ciel** : ni en haut (le téléphone, la vue tableau à part), ni dans le ciel plein écran —
  `#sky-bands`, sa place (`InfraSky.skyLists`, `bands`) et ses mutants (M8143, M8265, M8296) retirés avec lui. La vue
  tableau, sans centre, garde le bandeau d'audit et celui de la détection inerte dans le bloc DETECT ; la carte du
  module dans le ciel prend le bloc sans son bandeau, le défaut dit au-dessus.
Mesuré dans Chromium à 1 900 × 1 000, 1 430 × 1 129 et au téléphone à 390 × 844, DETECT inerte puis l'audit non lu en
plus, au repos puis au clic : les arcs en pointillé, la pastille « ⚠1 » puis « ⚠2 », le cœur vert ; au clic, les
étiquettes et la bonne carte (DETECT, puis le centre) ; aucune liste sous une autre, aucun défilement horizontal,
aucune erreur JS. Au téléphone, la carte monte en feuille ; la pastille y fait 14 px, comme le reste du dessin à
390 px. Tests : `tests/unit/test_console_sky_health.py` (le dessin monté sur un DOM du test, un clic donné à son
propre écouteur ; les défauts et les cartes de la page ; la raison du serveur et `/api/config`) ; mutants M8728–M8740,
et M8751–M8754 pour la relecture (`scripts/mutants/GRD2.py`) ; M7994, M8011 et M8189 réancrés ; M8143, M8265 et M8296
retirés par GRD2 (#1365).

**Une seule fenêtre par VM, qui juge ; le Skip ; ce qui aide à juger (JUG6, #1304, 29/11).** Jonathan, sur Imladris : dans
les détails d'une tuile, « to judge ▸ » ne faisait rien dans le ciel (JUG5) ; on ne pouvait pas acquitter sans juger ; et la
même carte se jugeait par quatre chemins aux gestes différents (la bulle, les détails, « to judge ×N », la liste). « Si moi
je m'y perds, les autres le seront encore plus. » Sur une maquette, une question à la fois (les cinq lignes « JUG6 » des
décisions) :
- **Une fenêtre par VM, « details »** (`showEscModal(key, focus)`) : « details ▸ » sur sa tuile, « ⚖ N to judge · details ▸ »
  dans sa bulle, « N to judge ▸ » sur un groupe de sa tuile et une ligne de To judge l'ouvrent, sur la carte cliquée (dépliée,
  amenée à la vue ; dans le ciel, la tuile épinglée derrière). Ses cartes : celles en attente sur la tuile et celles de la
  tuile encore à juger, une acquittée comprise (`_escWinCards`), par groupe comme sa tuile les range (`_groupEscs`), chaque
  groupe avec son geste (Approve & execute, Snapshot, Review & turn on, Approve et Reject d'une règle) et son Cmd, tant
  qu'une de ses cartes attend encore, visant celle-là (un groupe de cartes acquittées n'en offre aucun : son Snapshot
  partirait vraiment, la relecture) ; une carte
  sans rien à juger se lit entière (`_cardDetail`), l'Ack de son groupe pour geste. Une carte traitée là reste dite en bas
  jusqu'à la fermeture (« Done in this window »). Redessinée avec la liste et avec l'état, ce qui est tapé gardé, seulement
  tant qu'elle est celle ouverte (son titre et son propriétaire, `_escWinOpen`). Hors de portée, rien n'y écrit dans Azure
  (`_dropWrites`). Disparus : « to judge ×N » et sa fenêtre (`openJudgeGroup`), la fenêtre d'une carte (`openJudgeCard`), les
  verdicts de la bulle, `_verdictBtns`, `focusJudge`.
- **La même carte partout** (`eregion_console/static/judge_card.js`) : dans la fenêtre et dans To judge. Sa tête (le titre,
  l'IP visée, la confiance, l'heure ; dans la fenêtre, l'id, la technique, la sévérité ; dans la liste, sa cible dessous) ;
  repliée, l'essentiel de sa raison et « ▸ more » ; dépliée, **ce qu'on sait, rangé** : Happened (sa raison, l'explication du
  modèle, l'enquête ; depuis JUG9, #2026, l'explication seulement quand la raison ne la contient pas déjà : une carte du
  plan de contrôle ou d'identité écrit sa raison comme son explication suivie de sa sévérité, et la ligne grise répétait
  ses mots — Jonathan, le 16/12, sur « NSG changed outside Glorfindel » ; de même dans la fenêtre details, `_cardBody` ;
  tests `tests/unit/test_console_judge_card.py`, mutants M7953–M7955, `scripts/mutants/JUG9.py`), Glorfindel (ce qu'il a
  fait seul et sa vérification ; l'action qu'il recommande et pourquoi elle attend ; ou « Did nothing: this card only
  detects »), To check (ses étapes, ou le plan d'une carte d'identité ; sa requête), Helps (l'exercice et son run, la
  même IP revue, le nombre de fois, **le bilan de sa règle** : « this rule so far: 5 right · 1 wrong · 0 unsure », tel
  que `glorfindel report` le compte, exercices à part, `rule_record` de `/api/to-judge`) ; le verdict proposé d'un
  exercice (VP1) au-dessus de **sa question** : « Was blocking it right? », « Was isolating it right? » après une action
  prise seule, « Was “Isolate VM” the right recommendation? » pour une action retenue, « Was this a real threat, worth a
  card? » pour une détection ; puis **ses réponses**, la note sur sa ligne, chacune avec son sens sous son nom (« real
  threat » ou « good call », « nothing happened », « real, but too much », « can't tell »), après un trait **⏸ Ack**
  (« seen, judge later » : elle reste à juger ; une carte déjà vue dit « ✓ Acknowledged · still to judge » à sa place)
  et **↷ Skip** (« won't judge »). Les verdicts gardent leur nom partout.
- **Une carte qui se lit** (JUG10, #2028 ; Jonathan, le 16/12, sur la carte « Create forensic snapshot 62% » : « sacrée
  longue carte », le « less » tout en bas, le dossier immense, Happened illisible ; tranché sur une maquette). Dépliée,
  **Glorfindel passe en premier**, puis Happened : une ligne de To judge ouvre la fenêtre sur ce que Glorfindel a fait.
  **Happened dit d'abord le fait** (l'explication, quand la raison ne la contient pas : la condition de JUG9, `_jcFact`),
  puis **les notes de la watch, une par ligne**, deux lignes au plus chacune, comptées (« the watch's notes · 4 ») ;
  « ▸ all » les montre en entier, où que la carte soit dessinée (`_jcNotesOpen`, par son id). Les notes sont la raison
  découpée là où la watch les a collées, à chaque « . — » suivi d'une majuscule (`_jcNotes`) : un « — » à l'intérieur
  d'une note ne coupe pas, et le texte n'est jamais réécrit (il reste en français, comme la watch l'écrit). Une carte
  sans fait à part (plan de contrôle, identité, une détection sans explication) garde sa raison d'un bloc. Repliée, la
  carte dit le fait plutôt que la première note, qui était souvent le plafond d'une règle ; la raison passe dans son
  title. **Le dossier est replié** dans la carte comme ailleurs (`_dossierNote(c, true)`, sa ligne en résumé, son dépli
  gardé). **« ▾ less » en haut aussi**, sous ce dont parle la carte. **Le repli de l'opérateur est gardé quel que soit
  le chemin** : « ▾ less » le note (`_jcFold`, `_jcFolded`), et la fenêtre ouverte par une ligne de To judge déplie sa
  carte seulement si l'opérateur ne l'a pas repliée (`_jcFocus`, appelé par `showEscModal`) ; une carte jamais ouverte
  s'ouvre dépliée (décision 2). Limite : la carte d'une fenêtre sans réponse (`_cardBody`) reste comme elle était.
  Tests `tests/unit/test_console_judge_card.py`, `tests/unit/test_dossier_console.py` ; mutants M2252–M2259,
  `scripts/mutants/JUG10.py`.
- **Ce que le dossier a lu** (DOS11, #2030 ; Jonathan, le 16/12, sur la carte d'ephemeral-b : la ligne du dossier disait
  « Platform: unreadable (1 of 10) » alors que le dossier avait écarté la sauvegarde, aucun job du coffre à T ; tranché
  sur une maquette, deux choix A). **La ligne dit le fait, puis ce qui manque** : le fait de tête de chaque famille
  parle d'abord, le premier de son ordre déclaré qui s'applique, lu ou vide (« no job of the vault » est un fait,
  dessiné dans la couleur du texte, jamais grisé), sa première phrase ; puis ce qui manque à la famille, compté par état
  et nommé s'il y en a un ou deux (« · 1 of 10 unreadable (guest_context) »), dans la couleur de son pire état
  (`dossier_view._lead`, `_missing` ; `_dossierSegment`). Si le fait de tête manque lui-même, la famille dit son état
  comme avant ; aucun fait plus loin ne parle à sa place. **Happened porte un bloc « since the decision »** sous les
  notes de la watch : chaque lecture que l'enquête de la carte a laissée ouverte (`enquete.trous`) en face du fait du
  dossier qui lit la même source sur une fenêtre qui contient celle de l'enquête, par une table courte déclarée dans le
  code (`SINCE`, chaque paire vérifiée une à une) ; sans fait apparié, « not read by the dossier » ; un fait encore
  manquant dit « dossier: still waiting » ou « dossier: unreadable », jamais une absence. Un fait qui lit plus large que
  la lecture de l'enquête (`WIDER` : les `Accepted` de toutes les adresses sur 24 h, là où l'enquête ne gardait que
  l'adresse de la détection sur 5 min) répond quand il est vide ; lu, il dit sa portée, jamais « l'adresse s'est
  connectée ». L'en-tête dit quand le dossier s'est réglé par rapport à l'heure de la dernière décision de la carte
  (depuis DOS13, `decided_at`, qu'aucune note ne déplace ; sur une carte d'avant, `updated_at` d'une carte
  redéclenchée, qui a remplacé sa raison et son enquête, sinon sa première) :
  « settled 15 min later » ; réglé avant la carte : « beside the decision · … before », jamais « since ». Pas de dossier composé, pas
  de trou : pas de bloc. Le texte de la watch n'est jamais réécrit (`dossier_view.since`, le champ `since_decision` des
  cartes ; `_dossierSince`). La notice de Discord ne change pas. Tests `tests/unit/test_dossier_console.py` ; mutants
  M1471–M1479, `scripts/mutants/DOS11.py`.
- **Le bloc « since the decision » aussi dans TO JUDGE** (DOS12, #2036). `escalations.to_judge` construisait la carte
  d'une liste fermée de clés, sans l'enquête ni l'heure de la décision : la fenêtre « details » montrait le bloc,
  la liste TO JUDGE jamais. Elle sert désormais `enquete` (telle que la watch l'a écrite, bornée à l'écriture par
  `enquiry/decision.py` `carte`, comme `pending` la sert à la fenêtre de la VM ; jamais réécrite ; `None` si elle
  manque ou n'est pas un objet), `timestamp` et `updated_at` (`None` sur une carte d'avant). La route passait déjà
  par `with_dossiers` et la carte de la liste par `_jcKnown` : le bloc y paraît avec un trou, et l'enquête
  (`_enquiryNote`) aussi, comme dans la fenêtre, avec les verdicts donnés sur ses hypothèses (`hypothesis_verdicts`,
  relus par `hypothesis_verdict.of` : une hypothèse que l'enquête montre, un des trois mots ; `None` sans enquête) :
  la ligne dit « your verdict », et un verdict donné relit aussi TO JUDGE (`judgeHypothesis` → `refreshObservation`).
  Déplier l'enquête dans une ligne n'ouvre pas la fenêtre de la VM (`stop` sur son `<details>`, comme le dossier) ;
  une hypothèse ou une lecture qui n'est pas un objet (une ligne du store écrite à la main) n'est pas dessinée, jamais
  une exception qui fige la liste. Une carte d'avant reste à sa place, sans bloc. **Limite**, levée par DOS13 : l'heure
  de la décision était celle de la dernière mise à jour de la carte (`updated_at`), qui bouge aussi par `refresh()`,
  `note_identity_check` et `door_read`. Tests `tests/unit/test_observation.py`, `tests/unit/test_dossier_console.py`,
  `tests/unit/test_enquiry_learning.py` ; mutants M4546–M4553, `scripts/mutants/DOS12.py`.
- **L'heure de la décision, jamais déplacée par une note** (DOS13, #2076 ; relevé par la relecture de DOS11). Le bloc
  « since the decision » datait la décision par `updated_at`, que la watch déplace aussi pour une note : une note
  écrite après le réglage du dossier faisait dire « beside the decision · settled N min before » à tort. La carte
  porte maintenant `decided_at`, posé par la watch à sa création (la valeur de `timestamp`) et par la seule
  réécriture d'une nouvelle décision (le changement matériel de `record`, là où sa raison, sa confiance et son
  enquête sont remplacées) ; aucune note ne l'écrit : `refresh()` (l'attente de la corroboration, le drain, la
  réaffirmation), `note_identity_check`, `note_door_read`. `to_judge` le sert à côté de `timestamp` et d'`updated_at`
  (`None` sur une carte d'avant), `pending` sert déjà la carte entière à la fenêtre de la VM. `dossier_view.since`
  lit `decided_at`, sinon `updated_at`, sinon `timestamp` : une carte d'avant se lit comme avant. L'en-tête ne dit
  qu'une durée, aucune heure de la carte écrite brute. **Limite** (relecture de DOS13, écrite par DOC25) : `record`
  ne remplace l'enquête que si le déclenchement en porte une ; une réécriture matérielle sans enquête déplace
  `decided_at` et garde l'enquête d'avant, et une enquête posée sur une carte qui n'en avait pas, par un
  déclenchement non matériel, ne le déplace pas : l'heure lue peut ne pas être celle de l'enquête montrée, comme
  `updated_at` avant. Qu'aucune note n'écrive `decided_at` est tenu par un test, mais aucun mutant ne fait écrire
  `decided_at` par `note_identity_check` ni par `note_door_read`. Tests `tests/unit/test_dossier_console.py`,
  `tests/unit/test_observation.py` ; mutants M2332–M2337, `scripts/mutants/DOS13.py`.
- **L'enquête garde son dépli** (DPL1, #2046 ; relevé par la relecture r1 de DOS12). Le `<details>` de l'enquête
  (`_enquiryNote`) était redessiné fermé à chaque `refreshObservation` (toutes les 30 s, et après chaque verdict, dont
  un verdict donné sur une hypothèse dans l'enquête elle-même) : une enquête qu'on lisait se refermait sous les yeux.
  Son état ouvert est gardé par l'id de la carte, comme celui du dossier (`_enquiryOpen`, comme `_dossierOpen`) ; seul
  un clic sur son résumé le change (`enquiryFold`, dans la table `ACTIONS` de `glorfindel.js`). TO JUDGE et la
  fenêtre « details » dessinent l'enquête par la même fonction, par l'id de la même carte : dépliée dans l'une, elle
  l'est dans l'autre. Une enquête jamais ouverte reste repliée ; une carte sans id n'est jamais gardée ouverte. Tests
  `tests/unit/test_enquiry_learning.py` ; mutants M4554–M4557, `scripts/mutants/DPL1.py`. Depuis JUG12 (#2047),
  comme le dossier, l'état suit ce que le clic fait de la page (`_foldTo`, le `<details>` lu avant que le navigateur
  le replie), jamais une bascule de l'ensemble qu'un clic perdu dans un redessin laissait croisée ; mutant M3344.
- **« ▸ all » seulement là où une note est coupée** (JUG11, #2032 ; les relectures de JUG9 et de JUG10). Deux lignes
  dépendent de la largeur de la fenêtre (un 34 pouces, une moitié d'écran) : la page mesure les notes de la watch une
  fois dessinées, une fois par image pour toutes les cartes dessinées ensemble, et de nouveau à chaque redimensionnement
  (`_jcNotesFit`, `_jcFitSoon`). Une boîte dont chaque note tient dans ses deux lignes cache son « ▸ all », qui revient
  si une note est coupée (une fenêtre rétrécie) ; en entier (« ▾ shorter ») ou pas encore posée (un onglet caché, sa
  hauteur nulle), elle reste comme dessinée : au pire un bouton qui ne montre rien de plus, jamais une note coupée sans
  lui. Une explication que la raison contient, avec une espace ou un saut de ligne au bord, n'est dite qu'une fois, dans
  la carte et dans la fenêtre details (`_jcFact`, `_cardBody`). Limite figée par un test : une citation qui contient
  « . — » suivi d'une majuscule est coupée là aussi, son texte entier et dans l'ordre. Tests
  `tests/unit/test_console_judge_card.py` ; mutants M1602–M1605, `scripts/mutants/JUG11.py`. **Depuis JUG12** (#2047,
  la relecture de JUG11) : toutes les boîtes sont lues, puis tous les « ▸ all » écrits, car une écriture entre deux
  lectures reposait la page à chaque boîte d'une longue liste To judge. La liste To judge et le corps de la fenêtre
  details sont observés (`ResizeObserver`) : une largeur qui change sans celle de la fenêtre (la fenêtre d'une VM
  agrandie, une barre de défilement qui vient) les fait mesurer de nouveau. Sans `ResizeObserver` (un vieux
  navigateur), seul le redimensionnement de la fenêtre le fait. Mutants M4558 et M4559, `scripts/mutants/JUG12.py`.
- **La source en tête** (JUG8, #1977 ; Jonathan, le 11/12, sur la maquette « La source en tête », quatre questions).
  Sur une carte « Azure role assigned » ou « NSG changed outside Glorfindel », l'appelant, son adresse et « Detection
  only » étaient noyés dans une phrase grise de 10 px, coupée à deux lignes. Une carte qui porte le champ `who` de la
  watch (WHO1, `glorfindel/caller_who.py`) dit, **repliée, sous sa tête** : **Who** — le nom de l'appelant tel
  qu'Azure l'écrit (à défaut « object 1a2b3c4d… » ou « application … », sans rien « ? unknown caller » en ambre), son
  adresse, l'heure de l'opération en UTC ; **What** — le statut lu sur la ligne (lu à Start : en ambre, « may have
  failed after » ; absent : « no status on the row »), la cible ; **Does** — « nothing taken, nothing proposed », sa
  technique, critique s'il y a lieu ; et **DETECT ONLY** dans la tête, à côté de l'heure de l'opération. Dépliée :
  What, Does, puis **Line**, la phrase de l'Activity Log telle que la watch l'écrit, avec le bloc « since the decision »
  et l'enquête ; Does tient la place de la ligne Glorfindel, qui n'a rien pris ni proposé. **Les badges** : « operator
  account » en bleu quand la watch a reconnu l'object id de l'opérateur (`known: operator`, une comparaison exacte,
  jamais le nom), jamais en vert, c'est un fait et pas un verdict ; « ⚠ Glorfindel's identity » en rouge, une fois,
  quand la watch la reconnaît (`known: glorfindel`) ou la marque ; « ⚠ a rule Glorfindel manages » en rouge ;
  « several callers » en ambre ; « incomplete telemetry » brut. Un `known` ou une marque que la console ne connaît
  pas s'affichent bruts et échappés, jamais en vert (`eregion_console/static/judge_who.js`). **L'adresse nouvelle** :
  « new address » en ambre quand cet appelant et cette adresse ne paraissent ensemble sur aucune carte des 30 jours
  d'avant, les dernières 24 heures mises à part : un jeton volé ressemble à son propriétaire et vient en rafale,
  chaque carte de la rafale le dit, pas seulement la première. Sinon « Helps » dit « this caller, this address: N× in
  30 days ». La clé de l'appelant est celle de la watch (son object id, sinon son application, sinon son nom, en
  minuscules) ; l'heure d'une carte, celle de son opération, sinon celle où la watch l'a écrite, et une heure sans
  fuseau ne se place jamais. Ne rendent jamais une adresse connue, du côté sûr : une carte d'exercice (H-1) et une
  carte dont les lignes nomment plusieurs appelants (`several_callers`, AL1d), qui ne dit pas non plus sa propre
  adresse ; ni une carte jugée menace réelle (`right`) ou incertaine (`unsure`) : l'adresse est celle de l'attaquant,
  ou peut l'être, et un jeton volé jugé ainsi, revenu un jour plus tard de la même adresse, serait de nouveau gris, la
  carte rassurant sur l'adresse de l'attaquant (relecture 1). Seules une carte jugée fausse alerte (`wrong`) et une
  carte pas encore jugée rendent une adresse connue (`eregion_console/who_view.py`, le champ `who_seen` de
  `/api/to-judge` et de `/api/state`, le store lu seulement quand une carte porte `who`). **La limite, dite** : une
  rafale dure 24 heures. Un attaquant qui reste plus d'un jour sur la même adresse, ses cartes pas jugées, la rend
  « vue » sur ses cartes suivantes. Une carte jugée `right` (ou `unsure`) ne compte plus, elle seule : l'adresse
  reste vue sur une carte tant qu'une autre carte du même appelant et de la même adresse, pas jugée ou jugée `wrong`,
  la précède de plus d'un jour ; une carte d'exactement un jour avant est encore de la rafale (JUG12, la relecture de
  JUG8 : `<`, plus `<=`). L'adresse d'un attaquant déjà jugé `right` ou `unsure` y est dite nouvelle, le sens sûr ;
  depuis JUG12, le title de Helps le dit : « Its other cards of the 30 days, the same caller from the same address
  (exercises and the cards judged a real threat or unsure apart) ». Une adresse
  que la console n'a pas comparée (`who_seen` nul : une carte qu'on ne peut placer dans le temps, ou plusieurs
  appelants) ne prend jamais le gris d'une adresse vue sans le dire : son title dit « not compared ». Un nom très long
  est coupé (en entier dans son title), pour que « new address » ne sorte jamais des deux lignes ; dans la liste
  étroite du ciel, une ligne de To judge garde What, qui dit sur quoi porte la carte. **La ligne
  d'un groupe** de To judge (JUG7) dit ses auteurs et leur nombre (trois au plus, puis « and N more »), ses adresses,
  « ⚠ N new address » en ambre ou « seen before », « N from before » pour des cartes sans `who`, DETECT ONLY et la plage
  d'heures de ses cartes ; affichage seul, le groupe reste par règle et chaque carte garde son verdict. Une carte
  sans `who` (une carte d'avant WHO1, une autre famille) est dessinée comme avant, à l'octet ; tout ce qui vient
  d'Azure passe par `_attr`. Tests `tests/unit/test_who_view.py`, `tests/unit/test_console_judge_who.py` ; mutants
  M6202–M6207 et M7957, `scripts/mutants/JUG8.py`.
- **Un doublon jugé seul** (UND2, #2044 ; Jonathan, le 16/12, sur la maquette « Un doublon jugé seul », deux
  questions). Une carte « Detection not decided by the model » ne disait ni l'adresse, ni si elle s'était connectée,
  ni ce qui avait été décidé avant. La watch écrit désormais ces faits sur la carte (UND1, `glorfindel/card_rows.py`) :
  `rows`, une entrée par adresse, la plus récente en tête, dix au plus, chacune avec ses échecs, sa VM et la connexion
  que la corrélation a vue ; `rows_omitted`, ce que la borne a laissé de côté (peut surcompter, jamais sous-compter) ;
  `rows_since`, l'heure où la watch a commencé à les tenir ; `dedup_of`, la décision dont la fenêtre de dédoublonnage a
  tenu le dernier doublon. La console les dit en **deux lignes sous la tête**, carte repliée ou dépliée : **source** —
  l'adresse, « N failed attempts », la connexion (« logged in: compte, méthode, heure » en rouge avec le badge
  « account maybe compromised », « login not checked » en ambre quand la watch n'a pas pu ou pas lu, « no login from it
  seen (checked) » en gris) ; plusieurs adresses, **une ligne qui résume** (Q2 : B) : leur nombre, leurs échecs, les
  connexions vues et pas vérifiées avec leurs adresses (deux nommées, toutes dans le title), celles sans connexion
  comptées ; carte dépliée, une adresse par ligne en tête de Happened, la plus grave d'abord. **decided** — quand
  (« 93 s before » la dernière détection quand c'était un doublon, sinon l'heure), pour quelle adresse (« for this
  address » quand c'est la seule), son action et si elle a été faite, « ▸ its card » (la fenêtre de sa VM, sur elle)
  et son verdict ; « another address » en ambre quand la décision portait sur une autre adresse, « N other
  addresses » quand elle n'en couvrait qu'une. **Depuis JUG12** (la relecture d'UND2) : quand la carte a laissé des
  entrées de côté (`rows_omitted`), ses dix lignes ne disent pas tout. L'adresse décidée peut être parmi celles
  qu'elle n'a pas gardées, et chacune d'elles peut l'être. Le chip le dit donc : « maybe another address », « other
  addresses » (sans nombre), et « maybe other addresses » quand la seule adresse gardée est celle de la décision. Son
  title dit pourquoi. Plusieurs connexions pas vérifiées : « N logins not checked ». La carte décidée se trouve par
  son id ou son signal parmi celles de la page, sinon par le serveur dans le magasin
  (`eregion_console/undecided_view.py`, le champ `dedup_card` de
  `/api/to-judge` et de `/api/state`, le magasin lu seulement quand une carte porte `dedup_of`, et une seule fois
  par requête pour `who_seen` et `dedup_card`, `undecided_view.store_once`, depuis JUG12) ; nulle part — une
  décision sans action n'en écrit pas, une carte repliée sur une plus ancienne garde son signal, un magasin purgé —
  « its card: not found », en gris, jamais un lien. **Ce qui n'est jamais un nombre faux** : une heure de décision qui
  ne tombe pas dans la journée qui précède la dernière détection (une autre horloge, un champ forgé) dit « at a time
  not placed » ; une watch qui a redémarré pendant la vie de la carte (`rows_since` après `first_seen`) dit « since
  HH:MM:SS UTC », jamais un total. Des faits, jamais un verdict : ni « noise » ni « threat ». Une carte d'avant UND1
  (sans `rows`) est dessinée comme avant, à l'octet ; tout ce qui vient du magasin passe par `_attr`
  (`eregion_console/static/judge_undecided.js`). Dans la liste étroite du ciel, la ligne source reste, comme la cible.
  Tests `tests/unit/test_console_judge_undecided.py`, `tests/unit/test_undecided_view.py` ; mutants M2378–M2381 et
  M2395, `scripts/mutants/UND2.py`.
- **Qui a fait l'exercice** (WHO3, #2063 ; Jonathan, le 17/12, sur la maquette « Qui a fait l'exercice », A). Sur
  une carte du plan de contrôle, la watch écrit qui a agi (`known: injector` depuis WHO2 : l'object id d'Orodruin,
  `EREGION_INJECTOR_OBJECT_ID`, ou celui du moteur Stratus, `EREGION_STRATUS_OBJECT_ID` ou `_CLIENT_ID`) et, quand une
  fenêtre d'exercice couvrait l'opération sans en faire un exercice, la fenêtre et pourquoi (`who.window` : `run`,
  `why`, `said`, `glorfindel/caller_who.py` `with_window` ; marques `not_by_injector`, WHO2, et
  `not_stratus_exercise`, WSUB1). La console les montrait en badges gris bruts, la raison seulement dans la phrase
  grise. **Les badges nommés** : « injector » en violet, jamais en vert, un fait et pas un verdict (lequel, Orodruin
  ou le moteur, la ligne de l'Activity Log le dit : la console ne lit aucun nom ; depuis WHO5, ci-dessous, la watch
  l'écrit dans `who.injector`) ; « ⚠ not the injector » et « ⚠ not
  the Stratus engine » en ambre, chacun avec son title. **La ligne window**, sous who, carte repliée, quand la watch a
  écrit une fenêtre : le run, un lien vers sa page (`/runs/<id>`), et la phrase de la watch telle qu'elle l'écrit
  (`said`, à défaut sa clé `why`, brute), jamais réécrite, coupée à deux lignes et entière dans son title ; rien
  sans run ni phrase. La maquette ajoutait « · dedicated
  subscription » au run d'une fenêtre du moteur : laissé de côté, la marque `not_stratus_exercise` vaut aussi pour une
  fenêtre refusée (`not_the_dedicated_subscription`) et la phrase de la watch dit déjà « on its subscription » quand
  c'est juste. **« ⚠ outside any window »**, en ambre : un injecteur a fait l'opération et aucune fenêtre ne la
  couvrait, l'identité d'un injecteur utilisée hors de sa fenêtre. Deux faits de la watch, jamais une déduction de la
  page : `known` vaut « injector » (un seul appelant, jamais avec `several_callers`) et la source du cycle vaut
  `real` (WHO2 ne donne `exercise` que quand une fenêtre couvre l'opération *et* que son injecteur l'a faite), sans
  `window` sur `who`. Une source illisible (`unknown`) ou absente ne dit rien. La source est celle de la carte
  (`source`, `/api/state` sert les lignes du magasin), sinon celle de sa ligne dans le magasin, par son id : les
  cartes de To judge portent `exercise`, pas `source` (`eregion_console/who_view.py`, le champ `who_outside` de
  `/api/to-judge` et de `/api/state`, le magasin lu seulement quand une carte porte `who`). La ligne d'un groupe dit
  « injector » comme auteur et, en ambre, « ⚠ N outside any window », ses cartes qui le disent (la relecture de WHO3 :
  un groupe replié ne montrait que le violet), juste après ses auteurs et avant ses adresses, pour que les deux lignes
  d'un groupe chargé ne le coupent jamais (WHO4, #2068, mutant M2311, `scripts/mutants/WHO4.py`). Aucun changement dans `glorfindel/`. Une carte sans `who` est dessinée comme avant, à
  l'octet ; tout ce qui vient de la watch passe par `_attr` (`eregion_console/static/judge_who.js`). Tests
  `tests/unit/test_console_who_window.py` ; mutants M2162–M2168, `scripts/mutants/WHO3.py`.
- **Quel injecteur** (WHO5, #2079 ; Jonathan, le 18/12, « Un lot XS, dans la 0.8.10 »). Le badge violet disait
  « injector » sans dire lequel, et hors fenêtre rien sur la carte repliée ne disait quelle identité avait servi. La
  watch écrit désormais `who.injector`, le nom de l'injecteur qu'elle a reconnu, de la même lecture que `known`
  (`docs/glorfindel.md`, WHO5) ; la console le lit tel quel, jamais dans la phrase de la carte. **Le badge** devient
  « injector · Orodruin » ou « injector · Stratus engine », en violet, sur la carte (repliée et dépliée) et comme
  auteur sur la ligne d'un groupe ; son title dit l'identité (`EREGION_INJECTOR_OBJECT_ID`, ou
  `EREGION_STRATUS_OBJECT_ID` ou `_CLIENT_ID`) et ne renvoie plus à la ligne de l'Activity Log. **Un nom que la page
  ne connaît pas** : « injector » en violet, et le nom à côté, brut, gris, échappé (`_attr`), jamais en vert. **Une
  carte d'avant WHO5** (sans `who.injector`, ou vide) : le badge d'avant, à l'octet. Le nom n'est lu que quand
  `known` vaut « injector ». Aucune API ne filtrait les clés de `who` (`/api/state`, `/api/to-judge`,
  `escalations.to_judge`, `who_view.with_seen` le transmettent entier). Tests `tests/unit/test_console_judge_who.py` ;
  mutant M2357, `scripts/mutants/WHO5.py`.
- **Un principal qui restaure** (WHO6, #2158, constat du banc du 21/12). La Run Command de neutralisation d'un restore
  lancé du poste levait une carte qui ne nommait son appelant que par son id brut. La watch écrit désormais
  `known: restore` quand l'object id est l'un de `GLORFINDEL_RESTORE_PRINCIPALS` (`docs/glorfindel.md`, WHO6). **Le
  badge** « restore principal », en bleu comme le compte de l'opérateur (un fait, pas un verdict), sur la carte
  (repliée et dépliée) et comme auteur sur la ligne d'un groupe ; son title dit la variable et que la watch ne sait pas
  laquelle des paires c'est. Une carte d'avant WHO6 n'a pas ce `known` : dessinée comme avant. Tests
  `tests/unit/test_console_judge_who.py`.
- **Le Skip** : vue, jamais jugée — acquittée, hors de To judge, jamais un verdict (`escalations.skip`, la route
  `POST /api/escalations/{id}/skip` dans `eregion_console/judging.py`, hors d'`api.py`, qui en descend de 29 lignes). Le
  rapport la compte non jugée et dit combien (`skipped`) ; la mémoire n'en lit rien. Dans Discord, **↷ Skip**
  (`bot_verdict.py`).
- **Plusieurs d'un geste** (JUG3) : dans To judge et dans la fenêtre, la barre donne aussi **⏸ Ack** et **↷ Skip** pour les
  cartes cochées, leur récapitulatif disant ce que fait le geste (« Skip 3 cards? Never judged: they leave To judge, counted
  not judged. »).
- **Sur un téléphone** : les réponses trois par ligne, 44 px, Ack et Skip sur leur ligne, ce qu'on sait sur une colonne ;
  la tête d'une carte passe à la ligne (elle débordait de 203 px à 390 px, mesuré), celle de la liste du ciel reste sur une.
Mesuré dans Chromium à 1 440 × 900 et 390 × 844 (tactile), sur une VM portant une isolation retenue, un blocage pris seul,
une détection, un instantané recommandé déjà acquitté et un défaut de posture : la fenêtre s'ouvre sur sa carte, ses cinq
groupes et leurs gestes ; les réponses sur une ligne sous la note à 1 440 px ; au téléphone, aucun défilement horizontal,
chaque réponse à 44 px ; l'Ack laisse la carte à juger, « ✓ Acknowledged » ; le Skip la sort de To judge, dite en bas ; la
liste dessine la même carte ; aucune erreur JS. Tests : `tests/unit/test_console_judge_card.py` (judge_card.js exécuté),
`tests/unit/test_skip.py`, `tests/unit/test_console_judge_batch.py` et les tests de la console qui lisaient l'ancien code ;
mutants M8344–M8379 (`scripts/mutants/JUG6.py`) ; vingt-huit réancrés (JUG1, JUG3, JUG5, RTT1b, SKY6, VRD1, VP1, VP1b, et M224, M577, M588),
quatre retirés avec leur code (M6745 « to judge ×1 », M8341 le renvoi d'`openJudgeCard`, M7554 le titre de « ×N », M8150 la
ligne de To judge qui ouvrait la bulle, remplacée par la fenêtre).

**Le dossier d'une isolation sur ses cartes (DOS6, #1320, 30/11).** Les faits que l'humain lit avant de juger — la
décision notée, les faits du cycle, les lectures d'Azure (DOS4), les faits de KQL (DOS5) — sont sur la carte, jamais un
verdict ([`dossier-isolation.md`](dossier-isolation.md), §4.2, §11). La watch écrit le dossier ; la console le lit
(`eregion_console/dossier_view.py`), ne l'écrit jamais, et la page le dessine (`eregion_console/static/dossier_card.js`,
chargé avant `judge_card.js`) :
- **Où** : un champ `dossier` dans `/api/state`, sur l'état isolé d'une VM (le dossier composé pour cette isolation, par
  son `isolated_at` ; sinon, une isolation approuvée depuis une carte, le dossier de la proposition qui la proposait,
  jusqu'à un jour avant, jamais celui d'une autre isolation) et sur chaque carte du cycle (par son signal et sa VM ; la carte de la coupure suivie par la réassertion,
  par l'isolation de sa VM) ; dans `/api/to-judge`, sur chacune de ses cartes. `None` sans dossier.
- **La ligne d'un coup d'œil**, composée par le code, sur la carte repliée : un segment par famille (Platform, Host,
  Recurrence, Logins, After the action, Decision), chacun dans la couleur de son état. Une famille dont un fait est
  illisible dit « unreadable (1 of 3) », une qui attend « waiting, 3 min » (depuis le signal), une que son budget a tenue
  « not composed: ceiling reached » ; sinon la phrase de son fait de tête (le job du coffre, l'hôte face à l'invité, la
  récurrence, les `Accepted`, la coupure, la décision).
- **Le détail**, au dépli de la carte (« ▸ more », la ligne « Dossier ») : où en sont les lectures d'Azure (à faire, en
  attente du budget d'ARM, non composées, faites avec leurs appels et leurs requêtes, réglées, aucune pour une détection
  non attribuée, écrit avant DOS4), puis chaque fait : son code, son état, « to measure » et sa DH quand il l'est, sa
  phrase, sa raison quand il est illisible, sa source, son auteur (Glorfindel, la plateforme, l'invité forgeable ou
  provocable), l'heure de sa lecture, l'état de sa lecture et sa requête. Dans la fenêtre « details », une carte sans
  rien à juger (une `lesson_proposal` comprise) le montre replié sous sa ligne, et son dépli tient d'un rafraîchissement
  à l'autre (`_dossierOpen`, par l'id de la carte, l'action `dossierFold`) ; sur le badge ISOLATED, une puce « ▤ dossier » compte les faits illisibles
  et en attente, la ligne dans son titre.
- **Les états, dits tels quels** : read, empty, not applicable, unreadable (et pourquoi), waiting, not composed. Un état
  inconnu, une entrée d'une autre forme, un fichier qui ne se lit pas ou de plus de 1 Mo : illisible, jamais vide ni
  absent ; un lien n'est jamais suivi. Un budget éteint dit « not composed: off », jamais « ceiling reached ». Un dossier
  non composé par le plafond de DOS3, d'avant DOS4, le dit avec sa raison. Le répertoire est lu une fois par requête.
- **Rien du dehors écrit brut** : la phrase d'un fait porte ce qu'Azure ou l'invité a écrit ; tout passe par `_attr`,
  les comptes par `Number`. Une carte sans dossier ne dessine rien, et ne casse pas. **Aucun bouton** : le dossier n'est
  pas une action.
- `eregion_console/api.py` descend de six lignes (WCH1) : la porte de LEV2 (`door_view`) passe dans le même module.
Les textes de la console sont en anglais (ENG1a) ; la phrase d'un fait est celle que la watch a écrite (en français pour
ceux de DOS4, jusqu'à ENG1m). **À mesurer**, par Jonathan : une capture de la carte de bree rejouée sur un jeu d'exemple
(il n'en existe pas encore pour la page Glorfindel ; celui de `make console-shots` est celui de Dagorlad). Tests :
`tests/unit/test_dossier_console.py` (dossier_card.js et judge_card.js exécutés) ; mutants M6995–M6997, et de la
relecture M8480–M8483 (`scripts/mutants/DOS6.py`).

**Le satellite d'un coffre (SAT1, #1271, 27/11).** Jonathan, sur Imladris : le satellite `rsv-…` disait « 0 protected »
et ne tirait aucun fil, quand le bloc RECOVER du tableau disait « 2 protected · oldest 10.2h », aucune VM « unprotected ».
L'inventaire se lisait ; la 360° lisait le nom d'un élément tel quel (`_vmProtected`), le nom d'Azure
`VM;iaasvmcontainerv2;<rg>;<vm>`, où le bloc lit sa dernière partie (`_backupVmName`). Les deux le lisent de la même
façon. Et un inventaire non lu — pas encore, ou en erreur sans rien de bon gardé (`_vaultUnread` ; un délai dépassé
garde le dernier bon, `_backupStale`) — ne se dit jamais 0 : `_vmProtected` rend `null`, le satellite dit « not read
yet » ou « read error », sa carte « its inventory could not be read — » et l'erreur, aucun fil n'est tiré et aucune VM
n'est dite non protégée. Tests : `tests/unit/test_console_vault_sat.py` ; mutants M8171–M8174 (`scripts/mutants/SAT1.py`).

Laissé pour plus tard : une VM sous deux NSG ne dit que le premier ; le coffre d'une VM est celui de l'inventaire lu
(un seul tant que VLT1 n'a pas lu chaque coffre) ; un clic sur l'en-tête de la tuile, dans le panneau, change le pli
de la vue en tuiles sans effet visible (comme dans le tableau) ; un très grand parc (des centaines de planètes qui
tournent, leurs fils redessinés à chaque image) n'est pas mesuré.

### Le focus au survol dans la carte (FOC1, #1231, 26/11)

> **Retiré par OCT1** (#1240, 26/11) : tout le lot, avec la pieuvre : `infra_focus.js`, `_applyFocus`, ses tests et ses mutants. La 360° a son propre focus (SKY1).

Les fils de la pieuvre se croisent dès la deuxième rangée : on ne sait plus lequel va où. Jonathan a validé le focus
sur la maquette (la ligne « FOC1 » des décisions) et gardé la pieuvre comme vue par défaut.
- **Une tuile survolée**, ou qui a le focus du clavier (Tab : chaque tuile le prend), reste nette ; les autres tuiles
  et les nœuds des modules s'estompent à environ 30 % (`filter: opacity(.3)`, jamais leur opacité : le pulse d'une
  restauration ou d'une levée, qui anime l'opacité, la ramènerait). Ses fils passent au premier plan (déplacés en
  fin de calque), à 3 px ; les autres fils s'estompent à 10 %, un fil qui coule compris. Les nœuds d'où partent ses
  fils restent nets.
- **Un backend survolé** (une source de journaux, le contrôle réseau, un coffre) : ses fils et les tuiles qu'ils
  atteignent.
- **Environ 120 ms de délai** : d'une tuile à la voisine, la carte ne passe jamais par « rien », elle ne clignote pas ;
  le même focus redemandé pendant qu'il attend (un enfant de la tuile traversé) garde son délai, qui ne repart pas.
- **Le focus survit au rafraîchissement** (toutes les 5 s, `#topo-body` refait) : il est réappliqué aussitôt la carte
  refaite, avant le prochain dessin — la tuile focalisée ne clignote pas —, et la tuile qui avait le focus du clavier
  le retrouve (`focus({ preventScroll: true })`), comme le bouton de « group by ».
- **Aucun focus** pendant un glisser (retiré au départ du glisser), quand une fenêtre s'ouvre (retiré à son
  ouverture), ni au téléphone (sans fils), ni dans une autre vue que les tuiles : le tableau (TBL1) ne trace aucun
  fil vers ses lignes, et son passage retire le focus (`_focusEnv` dit la vue, `InfraFocus.allowed` la refuse) — le
  survol d'un backend au-dessus du tableau n'estompe rien. Un clic déplie toujours la tuile : le focus ne prend aucun clic. Sous
  `prefers-reduced-motion`, aucun fondu.
- **Chaque fil dit la tuile qu'il atteint et le nœud qu'il quitte** (`data-k`, la clé de la tuile ; `data-b`,
  `nb-<nom>` ou `module-protect`), posés juste avant qu'il soit tracé, échappés : c'est ce que le focus allume. Le
  focus survit à un redessin des fils. Ce qu'un focus allume, le délai et ses refus sont dans
  `eregion_console/static/infra_focus.js`, sans page ni minuterie à lui ; sans ce script, la console tient, sans
  focus. Les halos d'un backend et de la lueur d'un NSG gardent leur transition.

Mesuré dans Chromium sans tête sur le jeu d'exemple, à 1600 × 1000, à la vraie souris : rien à 50 ms, le focus à
300 ms (une tuile nette, quatre estompées, son fil à 3 px, PROTECT net) ; de gondolin à bree sans passer par rien ;
PROTECT survolé allume ses cinq tuiles et ses sept fils ; hors de la carte, plus rien ; une tuile prise au clavier,
la même chose ; un clic déplie toujours ; un glisser et une fenêtre retirent le focus aussitôt ; au téléphone,
aucun focus ; aucune erreur JS. Tests : `tests/unit/test_console_focus.py`, qui exécute `infra_focus.js` et le focus
de la page (`_applyFocus`, `_focusMove`, `_focusOf`) sur une page à lui ; mutants M7878–M7889, M7921–M7926 et
M7935–M7937 (`scripts/mutants/FOC1.py`). Dans la vue à 360° (SKY1), aucun focus non plus : son passage le retire.

### La pieuvre retirée (OCT1, #1240, 26/11)

Jonathan, le 26/11 : « la vue constellation sera la pieuvre à l'échelle, tout comme le tableau, donc petit ou grand
ça fait le boulot […] on oublie la pieuvre, on peut l'enlever carrément ». Ses fils se croisent dès la deuxième
rangée, et sur trois ou quatre colonnes ils deviennent vite illisibles. La carte n'a plus que deux vues, au
téléphone, sur un petit et un grand écran (la ligne « OCT1 » des décisions).
- **« VIEW · 360° · table »**. Sans choix, la 360° sur un grand écran, le tableau au téléphone, comme avant. Un
  navigateur qui avait gardé « tiles » reçoit la vue par défaut de son écran : il n'a jamais une page sans carte.
- **Ce qui part** : la vue en tuiles et ses couloirs ; ses cases vides et le glisser-déposer (l'ordre gardé dans le
  navigateur, `glorfindel_card_order`, n'est plus lu) ; les fils, leur svg et leur `ResizeObserver` (TOPO1) ; le
  focus au survol (FOC1, avec `infra_focus.js`) ; le `tabindex` des tuiles, qui ne servait qu'au focus.
- **Ce qui reste** : la tuile (`_tileHtml`), dans la ligne ouverte du tableau et le panneau de la 360° ; les blocs
  des modules (DETECT, PROTECT, RECOVER) au-dessus du tableau ; la lueur des VM d'un NSG survolé ; la légende (celle
  du tableau ne dit que Dots et Tiles) ; le conteneur qui survit au rafraîchissement ; ce qui est hors de portée.
- **Le tableau suit l'ordre des tuiles** : Entra ID et le plan de contrôle d'abord (IDT1), puis les VM. Sans le
  glisser, `_buildSlots` ne rendait que cet ordre à qui n'avait jamais glissé de tuile. Jonathan a tranché (26/11) :
  un ordre réglable dans le tableau viendra dans un lot à part, TBL2 (#1247) ; d'ici là, l'ordre par défaut.
- **Au-dessus du tableau**, les blocs des modules restent, sans les fils qui les reliaient à Glorfindel.
- **Les mutants des autres lots** : retirés quand leur règle ne vivait que dans la pieuvre, chacun avec sa raison
  dans son fichier ; réancrés là où leur règle vit encore. Le relevé est en tête de `scripts/mutants/OCT1.py`.

Mesuré dans Chromium sans tête sur le jeu d'exemple, à 1600 × 1000 et 390 × 844 : la bascule a deux boutons ; un
« tiles » gardé donne la 360° au bureau, le tableau au téléphone ; le tableau a ses lignes, ses tuiles dépliées et sa
légende sans fils ; aucune erreur JS. Tests : `tests/unit/test_console_table.py`, `tests/unit/test_console_legend.py`
et ceux des lots touchés ; mutants M7943–M7948 (`scripts/mutants/OCT1.py`).

### La priorité d'une VM : la marque sur la tuile, la page Config (CRT1, #1215, 26/11)

La classe d'une VM (`essential`, `standard`, `quiet` : [`classification.md`](classification.md), §7, Q2,
Q4) règle ce que Glorfindel dépense pour elle et son rang dans les files des appels au modèle, jamais ce
qu'il détecte ni ce qu'il fait seul. La console la montre, en lecture seule ; elle ne l'écrit pas (le
fichier à la main, puis la file signée : CFG5).
- **La lecture** : celle de la watch. `/api/state` porte `priority_levels`, le niveau de chaque VM de la
  carte par `level_of` (l'entrée exacte, puis le motif le plus long), les VM `standard` tues ;
  `eregion_console/config_state.py` (`levels`), dans la liste fermée des lecteurs de PR1
  (`tests/unit/test_priority_boundary.py`).
- **La tuile** : `ESSENTIAL` collé au badge du mode, `ESSENTIAL · ⚡ NON-DISRUPTIVE`, d'un seul tenant
  (jamais coupé par un retour à la ligne) ; en capitales, un trait cyan fin, jamais plein, jamais une
  couleur d'alarme (ni `--red`, ni `--orange`, ni `--yellow`). `quiet` en minuscules, en `--dim`, devant le
  mode. Rien pour `standard`. L'infobulle dit l'effet d'aujourd'hui, rien de plus (« its grave detections
  keep part of the model budget's reserve… ») ; dépliée, la tuile le dit en une ligne (« ESSENTIAL: its
  grave detections keep the model budget's reserve », « quiet: shown quiet: same rules, same budget ») —
  un téléphone n'a pas d'infobulle. La combinaison avec le mode est dite, jamais corrigée (Q4). Le code est
  dans `eregion_console/static/priorities.js`, chargé avant les autres scripts de la page.
- **La page Config** : en tête, la note de l'ancien format (`assets_notes` de `/api/config`, les mots de
  la watch, la commande `glorfindel config migrate` dedans) ; puis, après Autonomy, la section
  « Priorities » (`glorfindel_config.priorities`) : les entrées par niveau, leur raison, ce que chacune
  désigne aujourd'hui par la découverte (« N VMs today », « found by the discovery », la forme de la vue
  « Relaxed ») ; la réserve des graves que gardent les entrées `essential`, calculée par
  `model_budget.reserve_of`, le calcul même du registre (jamais un chiffre recopié : elle suit l'enveloppe
  du réel et son plafond) ; « none » sans entrée ; la ligne « isolated on their own » : une phrase par VM
  essentielle dont le mode (`resolve` : son entrée, les motifs, le défaut) n'est pas `human_only`,
  « vm-db-prod may be isolated on its own (non_disruptive): its service stops while it is isolated »,
  « none » sinon ; et « Set in the config file for now; the console will write it with the signed queue
  (CFG5). ». Aucun bouton, aucune écriture.
- **La vue « Relaxed »** : la sorte `priority` (une entrée d'`assets.list` qui ne donne qu'une priorité)
  est libellée « priority level » ; son texte reste celui de la watch.
- **Le téléphone** (§7.4) : la marque reste sous le nom de la VM, sur la ligne du mode ; « Priorities » en
  une colonne, chaque entrée sur deux lignes.
- **Hors du lot** : l'ordre des tuiles dans un groupe (`essential` d'abord, §4.6 de la note) et la marque
  sur une carte de TO JUDGE ou une cible de Dagorlad.

Tests : `tests/unit/test_console_priorities.py` ; mutants M7771–M7780 (`scripts/mutants/CRT1.py`).

### Les blocages d'une VM (CON-K, #498, 04/11)

Avant : dépliée, une carte rattachait à sa ligne de décision le premier blocage de la VM et taisait
les autres, dès qu'une décision de blocage avait moins de 24 h ; repliée, un badge par adresse
l'allongeait sans fin. « Extend to subnet » promouvait le premier blocage de la VM, quelle que soit
la ligne, et disait « the whole subnet » quoi que la promotion laisse de côté. « Unblock » lançait un
`reset` : tous les blocages et l'isolation.

- **La carte** (décision A du 03/11) : plusieurs blocages tiennent en une ligne (`_blocksSummary` :
  leur nombre, l'âge du plus récent et du plus ancien), repliée comme dépliée ; la carte garde sa
  hauteur. La fenêtre (`showBlocks`) les liste du plus récent au plus ancien, filtrables par adresse
  ou NSG, chacun avec ses boutons ; elle trouve sa VM par son identifiant de ressource, jamais par son
  nom (deux VM d'un même nom). Un seul : montré avec ses boutons. Un blocage étendu au sous-réseau
  reste sur la carte PROTECT.
- **Chaque bouton nomme son adresse** : `POST /api/action/block-promote/<vm>?ip=…` et
  `POST /api/action/unblock/<vm>?ip=…`. L'adresse est cherchée parmi les blocages actifs de cette VM
  (`_vm_block`) : sans adresse, ou une qu'elle ne bloque pas, la route refuse et rien ne part ; deux VM
  de ce nom, refusé (T1). « Unblock » lance `glorfindel unblock --yes -- <ip> <id>` : les autres
  blocages et l'isolation restent ; un retrait partiel (code 2) est dit en échec, une adresse dont
  aucune règle n'est trouvée est dite telle (« already removed? »), jamais « unblocked ». Le bouton
  « Unblock » d'un blocage étendu au sous-réseau, sur la carte PROTECT, aussi ; sa confirmation dit sa
  portée : la règle part du NSG du sous-réseau, et toutes les VM qui y sont redeviennent joignables
  depuis l'adresse. La commande montrée est l'argv lancé.
- **La promotion dit ce qu'elle laisse de côté** (`_promotion_said`) : une carte réseau sur un autre
  sous-réseau, ou illisible (`blocked_partial`) ; une règle gardée par la promotion (I4P,
  `kept_rules`) ; une autorisation qui passe avant le deny (`bypass`) ; d'autres ports encore
  joignables (`exposure`). Chacun est nommé comme le connecteur le nomme, échappé, dans une fenêtre
  (« extended — what it leaves out » : d'autres ports joignables laissent le sous-réseau couvert).
  « Extended to the whole subnet » n'apparaît que si la réponse dit `whole`.
- **Le conseil des drills** (suite de DG-d) : pour un nom que portent plusieurs VM inscrites, la
  commande dit « load it on the board and choose the VM there ». Enregistré de nouveau, le drill
  nommerait la VM de la même façon.
- **La relecture 5.5 (04/11)** a fait corriger : la confirmation d'« Unblock » disait « on this VM » pour
  un blocage étendu au sous-réseau ; la fenêtre cherchait sa VM par son nom ; une adresse sans règle
  trouvée se disait « unblocked » ; la commande montrée n'était pas l'argv lancé ; la fenêtre d'une
  promotion disait « not the whole subnet » quand seuls d'autres ports restaient joignables.
- Tests : `tests/unit/test_console_blocks.py`.

### Les détections du canal retour : signées ou refusées (CON-S, #534, 05/11)

Avant : la route `GET /api/channel/detections/<run_id>` rendait chaque blob du canal retour tel
qu'écrit, et la vue Runs les montrait tous sous « DELIVERED TO THE RUN ». Depuis SEC21 (#530), un
injecteur ne compte que les détections signées par la clé épinglée ; la console montrait aussi
celles qu'il refuse. Aucune décision n'en dépendait, mais l'opérateur pouvait croire mesuré ce qui
ne l'était pas.

- **La même vérification que les injecteurs** : la route lit les blobs du run par
  `watch_channel.read_named`, puis juge chacun par `watch_key.detection_refusal`, avec la clé que
  donne `watch_key.pinned` : celle de l'environnement de la console (`EREGION_WATCH_KEY`), jamais une
  clé lue dans le canal. Chaque détection est rendue `{"signal", "state", "why", "detection"}` :
  `signed` (la clé épinglée l'a signée, pour ce run, sous le nom de son signal), ou `refused` et la
  raison, mot pour mot celle du run (`watch_channel.vouched_detections` dit la même chose des mêmes
  blobs). `detection` est le blob tel qu'écrit, `null` s'il n'est pas un objet.
- **Sans clé épinglée**, ou une valeur qui n'en est pas une : `key` vaut `{"pinned": false, "why"}`,
  les mots et le geste de SEC19 (`make watch-key`, `make imladris-watch-key`). Chaque
  détection est alors refusée avec ces mots, même une que la watch a signée : aucune n'est présentée
  comme vérifiée. Avec une clé : `{"pinned": true, "fingerprint"}`.
- **Les comptes** : `signed`, `refused` (tous les refus), `refused_shown`. La route ne montre que
  `MAX_REFUSED` détections refusées au plus (20, la borne du run, SEC21) : un rédacteur du canal qui
  y dépose des centaines de blobs n'inonde pas la page. Les autres sont comptées. Une détection signée
  est toujours montrée, quelle que soit sa place dans la liste.
- **La clé dont on parle** : la console juge avec son propre `EREGION_WATCH_KEY`, l'injecteur avec
  celui d'Orodruin (`orodruin.env`). Les deux doivent épingler la même clé publique, celle de la
  watch ; sinon leurs verdicts peuvent différer. L'empreinte affichée en tête permet de les comparer
  (`make imladris-watch-key` donne celle de la watch d'Imladris).
- **Sans canal de stockage**, la route ne juge rien, comme avant : elle répond `configured: false`.
  Le canal local des verdicts (SEC18, `runs/verdicts/`) n'est pas lu par elle.
- **La page** (`injector.js`, `channelDetections`) : le titre dit « ON THE RETURN CHANNEL FOR THIS
  RUN — the run counts only those signed by the key it pins — judged here with the key pinned on this
  console », jamais « delivered ». En tête, l'empreinte
  épinglée et les comptes, ou, sans clé, « no watch key pinned on this console: no detection
  verified » et le geste. Chaque ligne porte `SIGNED` ou `REFUSED`, puis sa raison. `SIGNED` exige que
  la page ait vu la clé épinglée **et** que le serveur ait dit `signed`. Une ligne refusée est grisée.
  La raison, l'empreinte, le TTP, la règle et la VM passent par `esc`, et les comptes par `Number`
  (#254). Aucun script en ligne (#257).
- **Le compose** : le service de la console (`war-room`) reçoit déjà `EREGION_WATCH_KEY` depuis SEC19,
  la clé **publique**. Il ne monte pas le répertoire de la clé privée. Aucun droit nouveau. Sur Imladris, la
  ligne `EREGION_WATCH_KEY=` de `host.env` doit être remplie (`docs/demarrer/banc.md`, étape 5). Sinon
  la console le dit sur chaque détection.
- Tests : `tests/unit/test_console_signed_detections.py` (signée, non signée, d'une autre clé,
  changée, recopiée, pas un objet, sans clé, une valeur qui n'est pas une clé, la borne, la parité avec
  `vouched_detections`, la page, le compose) ; mutants M3750–M3759 (`scripts/mutants/CON-S.py`).

### Les gestes d'écriture par la file d'actions signée (FS1b, #563, 05/11)

**Le défaut depuis FSD1 (#1597)** — `EREGION_ACTION_QUEUE` vide ou absent vaut « 1 » ; avec
`EREGION_ACTION_QUEUE=0`, et rien d'autre, aucune demande n'est écrite — et depuis FS1e (#1599), aucun
appel direct ne reste : chaque route d'écriture refuse, dit la voie qui reste (la CLI de la watch sur son
hôte), et la page grise ses boutons (`tests/unit/test_action_queue_async.py`,
`tests/unit/test_action_boundary.py`). Avec la file, les routes d'écriture — Approve & execute (`/api/action/approve/{id}` :
isoler, bloquer, instantané, lever), Release, Reset (`revert`), Extend to subnet (`block-promote`),
Unblock, Snapshot — n'appellent plus Azure : elles déposent une **demande signée par la clé de la
console** (`~/.eregion/console/queue_ed25519`, tirée au démarrage de la console avec le drapeau, son
empreinte dite) dans `runs/console/queue/<id>.json` ; la watch répond par un reçu
(`runs/glorfindel/queue/console-<id>.json`) : `accepted` ou `refused` dans la vie de la demande
(120 s, plus l'écart d'horloge), puis `done` ou `failed` (600 s au plus, comme la CLI). La réponse,
tirée du reçu, est celle d'avant (`ok`, `result`, `verification` ; un refus : `error` et `refused`,
son code) et porte `via: "queue"` et l'id de la demande ; la demande est retirée une fois répondue,
et celles qu'aucune réponse n'a retirées le sont au bout d'une heure. Le geste est noté dans
`runs/console/manual_actions.jsonl` (le fil, les indicateurs) à partir du reçu, comme l'appel direct
le notait (`_note_queued`). Le restore n'y passe pas (FS1g). FS1b attendait le reçu dans la route ; FS1c ne l'attend
plus (ci-dessous).
- **Les gardes de la console restent, et la watch les rejoue** : `_approval_refusal` appelle le code
  partagé `glorfindel/approval.py` (la vérification après l'action, `verify_approved`, est à la watch
  seule depuis FS1e : la console n'exécute plus rien) ; `_APPROVABLE_TYPES` est
  `action_queue.APPROVABLE_TYPES`, importé, plus recopié. La console juge d'abord pour dire tout de
  suite ; la watch juge ensuite, sur sa propre lecture (l'âge de la carte : l'`issued_at` signé de sa
  proposition, jamais `last_seen`).
- **La demande d'une approbation nomme la carte et le condensé de la proposition** que la watch a
  signée dessus : une carte sans proposition (d'avant FS1, ou d'une autre main) est refusée tout de
  suite, `proposal_missing`, avec ce qu'en dit la watch. L'adresse saisie quand la carte n'en a pas
  part dans la demande ; celle d'une carte qui en a une ne se remplace pas.
- **L'humain** : `by.via = "console-token"` et `by.session`, 8 caractères hexadécimaux d'une HMAC par
  le jeton de la date d'émission de la session (le cookie ; « bearer » pour un script), jamais le
  jeton — deux navigateurs séparés au journal de la watch, rien de plus (§2.7).
- **Sans watch** (arrêtée, sans le drapeau, sans la clé de la console épinglée) : la route dit
  « the watch did not take the request in 120 s » et le geste à faire.
- **FS1c (#571, 05/11) : asynchrones.** La route ne l'attend plus : elle dépose la demande et rend
  aussitôt `{"via": "queue", "request": <id>, "pending": true}` (plus aucun fil de la console
  n'attend la watch). La page suit le reçu par `GET /api/queue/<id>` (`_settled`, `glorfindel.js`) —
  `waiting`, `received`, `accepted`, chacun dit —, puis reçoit la réponse que la route donnait
  (`ok`, `result`, `verification`, `said`/`whole` d'une promotion, `not_found` d'un déblocage, le job
  d'un instantané ; `error` et `refused`), ou `not_taken` (« the watch did not take the request in
  120 s »), `untrusted` (un reçu d'une autre clé que celle de la watch épinglée, `EREGION_WATCH_KEY` :
  les deux empreintes et le geste, jamais « pas de reçu »), `unknown`. Le geste est noté une fois, par
  la lecture qui retire la demande : celle de la page, ou l'état de n'importe quelle page
  (`/api/state` règle les demandes dont le reçu est venu — une page fermée avant son reçu compte).
- **Les boutons grisés selon la watch** : avec le drapeau, `/api/state` porte `queue` (`on`, `ok`,
  `why`), lu dans `runs/glorfindel/queue/status.json` que la watch signe (`action_queue.posture`) —
  jamais dans l'environnement de la console. Les boutons de `_WRITE_HANDLERS` sont grisés, la raison
  en titre (`_writesBlocked`), quand ce statut manque, n'est pas à croire, a plus de 60 s, dit la
  watch en lecture seule, ou n'épingle pas la clé de la console (ou une autre). Le démarrage de la
  console le dit aussi. En lecture seule (PST1, #1798), la clé est regardée quand même : épinglée,
  `queue` dit `state_ok: true` (verdicts, acquittements, Skip passent) et le démarrage le dit sans ✗,
  les actions restant grisées ; non épinglée ou une autre, `state_ok: false`, le ✗ au démarrage et
  une ligne dans le bandeau d'observation (`#observe-queue`, `_queueStateSaid`) avec le geste
  (`make queue-keys`). Détail : [file-actions-signee.md](file-actions-signee.md), §9.
- **L'attente bornée** : ce qui reste synchrone d'un geste — le dépôt (l'appel direct, jusqu'à
  FS1e, #1599, qui l'a retiré) — passe par un exécuteur à la console (`_gesture`, `GESTURES_IN_FLIGHT = 4`). Au-delà, refusé
  aussitôt (503, `busy`), jamais en file : une rafale de clics n'occupe plus les fils des autres routes.
  Un geste prend **une** place, à l'entrée de sa route (`_one_slot`), et la garde jusqu'au bout :
  refusé, rien n'est fait ; accepté, son action, sa vérification et sa note ont toujours lieu.
- **La file est le défaut depuis FSD1** (`docs/operations.md`, « La bascule du défaut sur Imladris » :
  les clés épinglées avant la release). Sans la clé de la console épinglée, ses boutons d'écriture sont
  grisés et disent pourquoi — jamais un refus muet.
- Code : `eregion_console/action_requests.py` (`deposit`, `follow`, `posture`, `answer`),
  `eregion_core/action_queue.py` (`deposit_request`, `follow`, `receipt_said`, `posture`) ; tests :
  `tests/unit/test_action_queue_async.py` ; conception : [`file-actions-signee.md`](file-actions-signee.md), §9.

### Ce qui vient du dehors (#254)

Une carte, une règle, une ligne du fil, une erreur : du texte d'Azure (le nom d'une ressource, d'une
application Entra ID), du modèle, d'une règle, ou d'un rapport de run tiré du canal d'exercice (un hôte
moins sûr que la console). Écrit brut dans `innerHTML`, il s'exécute dans la console et peut appeler ses
routes. Deux défenses : l'échappement (#254), et la CSP `script-src 'self'` (#257), qui refuse tout script
que la console n'a pas servi en fichier.

- **Rien du dehors n'est écrit brut**, nombres compris : le serveur relaie des rapports dont le type
  n'est pas garanti. Dans le texte de la page ou un attribut entre guillemets doubles : `_attr`
  (glorfindel.js) ou `esc` (`Console.esc`, les autres pages) ; `_attr` accepte toute valeur
  (`String(s ?? '')`) et échappe `& " ' < >`.
- **Aucun gestionnaire `on…` ni script en ligne** (#257) : les scripts des pages sont des fichiers
  (`glorfindel.js`, `overview.js`, `injector.js`, après `console.js` et `exercises.js`). Un élément
  nomme son action : `${_on('click', 'showEscModal', vm)}` écrit `data-on-click="showEscModal"` et ses
  arguments en JSON dans `data-click-args`, échappés par `_attr`. Un écouteur par événement, sur le
  document et en phase de capture, appelle l'action dans `ACTIONS`, une table fermée (un nom qui n'y
  est pas ne fait rien, jamais `window[nom]`). L'élément le plus proche prend l'événement, comme le
  faisait `event.stopPropagation()` pour un bouton dans une carte ; `data-on-click="stop"` sert aux
  éléments qui ne faisaient que l'arrêter. Le glisser-déposer et le survol des NSG passent par le même
  chemin (`dragVm`, `dropOn`, `_glowNsgVms`…). `_js` a disparu : un argument n'est plus du JavaScript.
  Le nom d'une action est toujours un littéral de la page : la valeur d'un `data-on-*` n'admet rien
  d'autre (ni une donnée, ni une donnée échappée), et `setAttribute`/`dataset` ne l'écrivent pas.
- **Ce que la CSP laisse** : un élément injecté malgré tout, avec un `data-on-click` qui nomme une action
  de la table, s'exécute (vu dans Chromium : `<b data-on-click="refreshBackups">`). Il ne peut faire que ce
  que fait un bouton de la page, et le répartiteur borne ce que l'élément porte :
  - les arguments sont des chaînes, des nombres, des booléens ou `null`, jamais un objet — sinon
    `doApproveAction(id, vm, {scope, ip})` sauterait la fenêtre de portée ;
  - le mode d'une VM ou le mode par défaut ne se lit que dans un `<select>` de la page
    (`modeChange`, `defaultMode`) ;
  - les gestes qui écrivent gardent leur confirmation ou passent par le serveur, qui refuse en lecture
    seule et refuse une carte trop vieille ou non attribuée.

  L'échappement reste la première défense ; la CSP retire seulement l'exécution de code.
- **La CSP** : `script-src 'self'; object-src 'none'` en plus de #222. Une `<img onerror>` injectée de
  force, au-delà de tout échappement, ne s'exécute plus. Les styles en ligne restent permis : une
  injection de style est bien moins grave, et `style="…${_attr(x)}"` n'en sort pas.
- **Le début d'une URL** (`href="${…}"`, et après un `/` de tête : `/${x}` avec x = `/hôte` mène à un
  autre site) ne prend que `encodeURIComponent` : un `javascript:` échappé en HTML en reste un. Un
  attribut s'écrit entre guillemets doubles ; `srcdoc` ne prend aucune valeur.
- **`scripts/console_escaping.py` le vérifie** (`python scripts/console_escaping.py` : où, quoi, d'où).
  Il suit une valeur en au plus `STEP_BUDGET` pas (20 000 ; une valeur de la page en prend au plus quelques dizaines),
  puis la compte non échappée : une trouvaille, jamais un silence (ESC1, #1550 : un cycle suivi sans fin, sous M1088,
  avait fait tomber trois fois la machine de la porte de la 0.7.4).
  Il lit les scripts de chaque page et suit ce que peut contenir chaque `${…}` d'un gabarit HTML et
  chaque valeur donnée à `innerHTML`. Il suit les branches d'un ternaire, `||` et `+`, une variable
  jusqu'à sa déclaration et ses affectations, un `push` ou une `Map`, une fonction de la page jusqu'à
  ses `return`, un paramètre jusqu'aux arguments de ses appels ou aux éléments de son tableau
  (`.map`). Le champ d'un objet que la page a écrit est lu par sa clé. Une valeur est propre quand
  c'est un littéral, un nombre calculé, une table de la page ou un échappement reconnu par sa
  déclaration (une variable locale nommée `esc` n'en est pas un). Le reste est brut : un champ de ce
  qu'a envoyé le serveur, l'argument d'un callback ou d'une fonction d'`ACTIONS`, une erreur, la barre
  d'adresse. Un `.length` n'est un nombre que sur un tableau, une chaîne ou un `Set` que la page a faits :
  d'un objet du serveur, il passe par `Number(…)`. Une concaténation se lit comme un gabarit : la place
  d'une valeur se déduit des chaînes avant elle.
  Il refuse aussi, où qu'ils soient écrits : un gestionnaire `on…`, un `<script>`, une URL
  `javascript:`, `srcdoc`, et les API qui écrivent du HTML ou du code hors d'`innerHTML` et qu'il ne
  suit pas (`document.write`, `el['innerHTML']`, `Object.assign(el, {innerHTML})`,
  `createContextualFragment`, `DOMParser`, `setAttribute` d'un gestionnaire ou d'une URL, `.href =`,
  `eval`, `new Function`, une chaîne donnée à `setTimeout`). Il compte les `${…}` qu'il lit, et le test
  les compare à un décompte fait à part : un gabarit sauté ne passe pas inaperçu.
  `ALLOWED` nomme, avec sa raison, ce que le lecteur ne sait pas suivre ; il est vide.
- **Vérifié dans Chromium** (28/10) : une console locale sur des cartes, une isolation, un fil et des
  actifs piégés, chaque élément `onclick` cliqué. Sur `main`, 14 images injectées et des charges
  exécutées, au chargement comme au clic ; avec #254, aucune, aucune erreur JS, et les arguments
  arrivent intacts aux fonctions.

**Mutants M580–M599** (`tests/unit/test_console_escaping.py`) : douze endroits de la console réécrits
bruts (fil, fenêtre et ligne d'une règle, décisions, titres de carte, configuration, un gestionnaire,
l'IP à bloquer), `_attr` et `_js` affaiblis, l'accueil, et le lecteur lui-même (`||`, les attributs
`on…`, une `Map`, l'argument d'un callback de promesse). Le test vérifie aussi le lecteur sur de petites
pages écrites pour lui.

**#257** (28/10, avec S1–S8 de la relecture de #256) : vérifié dans Chromium sur la même console
piégée, `main` en regard. Bouton par bouton, chaque élément déclare le même appel, avec les mêmes
arguments (89 sur 89 ; le Cancel de la fenêtre est une propriété). Le glisser-déposer d'une carte sur une
autre fait le même `dropOnSlot`, et la fenêtre s'ouvre et se ferme comme avant. La bulle des capacités
reste ouverte. Aucune violation de CSP venue de la page, aucune erreur JS. Une `<img onerror>` injectée de
force s'exécute sur `main` ; avec #257, la CSP la bloque. **Mutants M1080–M1099** : la CSP, un gestionnaire
ou un script en ligne de retour, le répartiteur (table fermée, élément le plus proche, phase de capture),
les arguments non échappés, une action absente de la table, et le lecteur pour S1, S2, S4, S5, S6, S8.

### La frontière de la console (SEC1, #272, 0.4.3)

La console agit sur Azure ; elle ne répond qu'à ses propres pages et aux scripts qui ont son jeton.
Tout se joue dans un seul middleware ASGI (`_TokenAuthMiddleware`, `eregion_console/api.py`), avant
toute route, WebSocket du fil compris. Dans l'ordre :

1. **Le nom d'hôte** : un nom de la boucle locale (`localhost`, `127.0.0.1`, `[::1]`) ou un nom de
   `EREGION_CONSOLE_HOSTS`, quel que soit le port — un tunnel (`ssh -L`) ou la console d'une équipe
   (`EREGION_CONSOLE_PORT`) publient un autre port que celui où la console écoute. Sinon 403.
2. **L'origine d'une modification** (POST, PUT, PATCH, DELETE, le WebSocket) : celle de la console,
   schéma et `Host` exacts (le port compte : une autre page de `localhost` est une autre origine). Sinon 403.
3. **Le jeton, toujours** : celui du déploiement (`EREGION_CONSOLE_TOKEN`, ou son ancien nom), sinon
   celui que la console a tiré à son premier démarrage, gardé dans `~/.eregion/console/token`
   (mode 600), le répertoire que seul son service monte (SEC10), jamais imprimé (`make console-url`
   le lit). Aucun mode sans jeton, les tests compris (le conftest en pose un). Le cookie est une
   session : sa date d'émission signée par une HMAC du jeton, valable 12 h, jamais le jeton ; une
   rotation du jeton (`eregion rotate-token`) refuse toute session de l'ancien à la requête suivante,
   nommé par le port que le navigateur a joint (`eregion_console_<port>` : un navigateur partage ses
   cookies entre les ports d'un hôte) ; `Secure` en HTTPS. Le fichier n'est jamais lu à travers un lien.
4. **Une modification d'un navigateur** (par le cookie) porte son `Origin`.
5. **Une modification porte un objet JSON** (`Content-Type: application/json`) : sinon 415 ou 400.

Côté pages, `_post(url, body, method)` envoie chaque modification en JSON, et `_seg(nom)` encode
chaque segment de chemin construit avec un nom (VM, carte). Restore n'est plus qu'une restauration de
carte : le serveur refuse une carte ancrée, comme la page et le bot. Et il demande son moment
(SEC4c) : la fenêtre pré-remplit le champ (`GET /api/restore/plan/<vm>`), montre les points d'avant ce
moment en lecture seule (« ↺ Points before this moment » les relit pour un autre moment), envoie
`before` ; le serveur refuse sans lui. Un refus de la commande revient sur la carte (« ✗ Restore
refused or failed »), échappé. Vérifié dans Chromium (29/10, chrome-headless-shell, console locale
sur un HOME jetable, points et commande remplacés, un point et une sortie piégés `<img onerror>`) :
le champ, la raison, les points, la relecture pour un autre moment, l'envoi avec `--before`, le
refus sur la carte ; aucune image injectée, aucune erreur JS ni violation de CSP. Config reçoit les identifiants
Azure masqués. En-têtes : la CSP prend `default-src 'self'`, `style-src 'self' 'unsafe-inline'` et
`img-src 'self'` (aucune ressource bloquée dans Chromium), `X-Content-Type-Options: nosniff`,
`Referrer-Policy: no-referrer` ; ni schéma OpenAPI ni `/docs`.

**Vérifié dans Chromium** (28/10, chrome-headless-shell, console locale sur un HOME jetable, réseau
limité à la boucle locale, connecteur Azure et commande `glorfindel` remplacés) : par un relais local
qui joue le tunnel (`http://localhost:<port>/?token=…`, port publié différent du port d'écoute), la
page du jeton puis son formulaire, `?token=` une fois, chaque page (aucune violation de CSP, aucune
erreur JS, aucune requête refusée, le fil en WebSocket ouvert), et chaque bouton de Glorfindel et de
Config (Release, Restore, Cmd, Snapshot, Approve & execute, les verdicts, le mode par défaut) : chaque
modification part en JSON et répond 200. Deux fois : jeton tiré au premier démarrage, puis jeton du
déploiement (le mode d'Imladris).

**Mutants M1170–M1189** (`tests/unit/test_console.py`) : le nom d'hôte ignoré ou lu comme une
sous-chaîne, l'origine ignorée, le WebSocket hors des modifications, le port de l'origine ignoré, la
modification d'un navigateur sans origine, aucun jeton qui ouvre tout, aucun jeton tiré, le fichier du
jeton lisible par tous, le jeton dans le cookie ou accepté comme cookie, `Secure` jamais posé, une
modification d'un autre type ou sans corps, les en-têtes et `default-src` retirés, le schéma servi,
l'abonnement entier dans Config, une carte ancrée restaurée, un nom de VM brut dans un chemin.
M404, M568, M1080–M1082 suivent le nouveau code.

**Relecture (5.5)** : en lecture seule, les boutons qui écrivent sont de nouveau grisés (le garde lisait
`onclick`, disparu avec #257) ; un cookie par console ; le fichier du jeton jamais lu à travers un lien ;
l'URL écrite sans tampon (un conteneur n'a pas de terminal) et `make console-url` ; compose passe
`EREGION_CONSOLE_HOSTS`. Mutants M1300–M1305.

## 4. Maquettes

Les valeurs sont illustratives. L'onglet actif est entre crochets, l'onglet grisé entre `░`.

**Overview, tous les composants**

```
EREGION  [Overview]  Glorfindel 3  Annatar  Gothmog    ● watch · 12s ago  ● return channel · 18s ago  ⚙ Config  16:51 UTC
────────────────────────────────────────────────────────────────────────────────────────────────────────────
Observation — Glorfindel detects and recommends; nothing is executed. The mode is locked to human-only by
the deployment (read-only credentials), not by this page.
────────────────────────────────────────────────────────────────────────────────────────────────────────────
┄┄ UI-2 ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
 TIME TO CONTAIN      CONTAINED ALONE     WRONG DISRUPTIVE    COVERAGE · 30 d     LAST PROOF
 — human-only         — observation       0% of 13 judged     5 / 6 detected      2h ago · T1136.001
 detect 1m47 · decide 2m05 (median, 7)    real traffic, 7 d   faults: 1, held     ✓ under 30 days
┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
GLORFINDEL   3 to judge ▸            wrong 0% of 13 judged (7 d)          mode OBSERVE-ONLY · human-only
ANNATAR      last run   T1136.001 account-creation   2h ago   PASS · detected +2m09 → snapshot 40%, held ▸
             last campaign   20261023T081120Z   4/4 executed · 4 detected ▸
GOTHMOG      last run   vm-shutdown   1h ago   PASS · nothing disruptive, as expected ▸
CHANNELS     exercise channel on · newest window 1h05 ago · live windows: none · published beat 18s ago
```

**Overview, Glorfindel seul**

```
EREGION  [Overview]  Glorfindel 3  ░Annatar░  ░Gothmog░                 ● watch · 12s ago  ⚙ Config  16:51 UTC
────────────────────────────────────────────────────────────────────────────────────────────────────────────
GLORFINDEL   3 to judge ▸            wrong 0% of 13 judged (7 d)          mode OBSERVE-ONLY · human-only
ANNATAR      not set up — no attack has tested Glorfindel here (what it adds ▸)
GOTHMOG      not set up — no fault has tested Glorfindel here (what it adds ▸)
PROOF        none yet: Glorfindel's detection and response are unproven on this infrastructure
```

**Page d'installation, `/annatar` grisé**

```
ANNATAR — attacks run against Glorfindel                                                 not set up here
What it adds    Proof that Glorfindel detects real techniques: each attack, when Glorfindel saw it and
                what it decided, and the coverage of the catalogue.
What it needs   Glorfindel's watch running (it measures the detection); Orodruin, armed; target VMs
                enrolled (eregion-target, eregion-zone); the exercise channel to this host.
How             Guide ▸   then, on Orodruin: annatar run <scenario>
Found here      no Annatar run, window or campaign in runs/; no exercise channel configured.
                To show this section anyway: eregion console --sections annatar
```

**Glorfindel, `/glorfindel`**

```
EREGION  Overview  [Glorfindel 3]  Annatar  Gothmog    ● watch · 12s ago  ● return channel · 18s ago  ⚙ Config  16:51 UTC
────────────────────────────────────────────────────────────────────────────────────────────────────────────
Observation — Glorfindel detects and recommends; nothing is executed. …
────────────────────────────────────────────────────────────────────────────────────────────────────────────
TO JUDGE · 3                         │ INFRASTRUCTURE                         mode OBSERVE-ONLY · human-only
 Block 203.0.113.7:22  82%    2m ago │           DETECT       PROTECT       RECOVER
 vm-…-bree · ssh-brute-force · T1110 │    ┌ vm-celebrimbor-bree ───────┐ ┌ vm-celebrimbor-gondolin ───┐
 [note……]  ✓ Right  ✗ Wrong  ? Unsure│    │ HUMAN-ONLY          ✓✓✓✓   │ │ HUMAN-ONLY  EXERCISE       │
 Snapshot  40%               17s ago │    │ Block IP 82% — pending     │ │ Snapshot 40%               │
 ⚑ exercise · run …150000Z ▸ annatar │    │ ▸ Approve & execute   Ack  │ │ Ack   Cmd     to judge ▸   │
 [note……]  ✓ Right  ✗ Wrong  ? Unsure│    │ Cmd             to judge ▸ │ └────────────────────────────┘
LIVE FEED ● live                     │    └────────────────────────────┘
```

**Annatar, `/annatar`** (Gothmog suit le même plan, avec FAULTS et le tableau des sondes avant et
après)

```
EREGION  Overview  Glorfindel 3  [Annatar]  Gothmog    ● watch · 12s ago  ● return channel · 18s ago  ⚙ Config  16:51 UTC
────────────────────────────────────────────────────────────────────────────────────────────────────────────
ANNATAR — attacks run from Orodruin, armed, and what Glorfindel did. This page never launches a run.
EXERCISES · 11          windows [7 days ▾] │ CAMPAIGNS · 1    [30 days ▾] │ TECHNIQUES · 5 implemented
▾ CLOSED T1136.001 account-creation 16:31  │ ▸ DONE 20261023T081120Z      │ T1041      detected    3d
  ⚔ detected +2m09 → snapshot 40%          │   4/4 executed · 4 detected  │ T1110.001  detected    3d
    held (human_only)          1 card ▸    │                              │ T1136.001  detected    2h
  WINDOW run 20261026T153109Z → vm-…-gondolin                             │ T1486      —
  GLORFINDEL 1 cycle … · CARDS 16:34 low_confidence ▸ · RUN REPORT PASS   │
```

## 5. Plan

### Ce qui change

| Où | Changement | Qui |
|---|---|---|
| `eregion_console/` | `api.py` (l'ancien `glorfindel/api.py`, déplacé tel quel puis complété : pages, redirections, jeton, `/api/sections`) ; `sections.py` (le registre) ; `cli.py` (`eregion console [--sections]`) ; `static/` : `overview.html`, `glorfindel.html` (ex-`index.html`, sert aussi `/config`), `injector.html` (ex-`atelier.html`, une seule page pour Annatar et Gothmog, filtrée par le chemin, qui montre aussi la vue « non installé »), `exercises.js`, `console.js`, `console.css` ; depuis #257, le script de chaque page est un fichier (`overview.js`, `glorfindel.js`, `injector.js`). Un module par section reste possible plus tard : comme Glorfindel est toujours là, aucune route n'a besoin d'être enregistrée sous condition | War Room |
| Jeton | `EREGION_CONSOLE_TOKEN` s'il n'est pas vide, sinon `GLORFINDEL_WARROOM_TOKEN` ; avertissement si les deux diffèrent. Cookie inchangé | War Room |
| Dans la même PR, hors périmètre | `pyproject.toml` : le paquet, le script `eregion`, l'extra `console` (`war-room` gardé), les pages en données du paquet (aucune n'est déclarée aujourd'hui : un `pip install` sans `-e` les perdrait). Le Dockerfile de Glorfindel : `COPY eregion_console/`. Depuis M-3, il installe les dépendances verrouillées (`requirements/glorfindel.txt`, avec FastAPI et uvicorn), puis le paquet sans dépendances : l'extra `console` reprend celles de `war-room`, à vérifier contre le verrou. `docker-compose.yml` : le montage de `static` et la commande. L'import de `glorfindel/cli.py`. Les imports des tests et de `scripts/mutation_check.py`, dont 5 mutants visent `glorfindel/api.py` | War Room, avec l'accord de General et de Glorfindel |
| Glorfindel (UI-1b) | l'alias caché `glorfindel war-room` ; les textes « War Room » d'`agent.py`, `readiness.py` et `jobs.py`. Vérifier qu'aucun n'entre dans ce que voit le modèle | Glorfindel |
| General (UI-1c) | Makefile, `status.sh`, `host_env.py`, `host.env.example` (les deux noms du jeton) ; `CLAUDE.md` (table des sessions, index des docs) et le fichier de rôle (une session « Console » ?) ; profils de la 1.0 et D1 dans la feuille de route ; doc hors console | General |
| Plus tard (UI-1d) | le service compose `console`, nommé aussi dans `infra/glorfindel-host/deploy.sh` (`up -d watch war-room bot`) et `status.sh` ; la sortie Terraform `war_room_tunnel` au prochain apply d'Imladris | General et Jonathan |
| Doc | README, `docs/glorfindel.md`, `operations.md`, `fichiers-cles.md`, `architecture.md`, `azure.md`, `design/preuves.md`, `observation.md`, `infra/glorfindel-host/README.md`. Le CHANGELOG passé et `historique.md` restent tels quels | War Room pour la console, General pour le reste |

### Pièges

- **L'alias du jeton.** Compose passe `${VAR:-}` : la variable est toujours définie, vide si elle
  n'est pas posée. Une lecture « la nouvelle si elle existe » couperait le jeton sur Imladris. La règle
  est : la nouvelle si elle n'est pas vide.
- **Le service compose renommé.** L'ancien conteneur garde `127.0.0.1:7007`, et le nouveau ne démarre
  pas. Il faut `up -d --remove-orphans` une fois, mesuré en local d'abord. D'où UI-1d, à part.
- **Les branches ouvertes.** Le déplacement d'`api.py` entre en conflit avec toute branche qui le
  touche. Aucune n'était ouverte le 26/10 : il faut revérifier avant UI-1.
- **L'ordre des lots.** Avant le lot de la vérification avant d'agir, un run peut encore partir sans
  watch et finir en `unknown`. UI-1 l'affiche comme aujourd'hui.

### Tests et mutants d'UI-1

**Redirections et jeton**
- `/atelier?since=30d` → `/?since=30d` ; `/api/atelier/exercises?since=7d` →
  `/api/exercises?since=7d`.
- `/runs/<id>` mène à la section de son injecteur, et refuse `..`.
- Chaque page est derrière le jeton : une page 401 pour un navigateur, un 401 JSON sinon.
- Les routes d'exercices, de campagnes, du catalogue et des canaux sont des GET.
- Le jeton : sous son nouveau nom, sous l'ancien, une nouvelle variable vide avec l'ancienne posée,
  et les deux qui diffèrent.

**Sections**
- Glorfindel reste actif sans configuration, et `--sections annatar` ne l'enlève pas.
- La disponibilité suit l'injecteur des fichiers de `runs/`.
- `--sections` l'emporte sur la détection.

**Commande et rendu**
- `eregion console --help` répond, et `glorfindel war-room` appelle toujours `serve`.
- Rendu dans Chromium headless à 1440 et 1600 px : chaque page, avec et sans données, pour trois
  combinaisons (tout, Glorfindel seul, Glorfindel + un injecteur). C'est la leçon de #198.

**Mutants M400–M407**
- M400 : `/atelier` ne redirige plus.
- M401 : la redirection de l'API perd la requête.
- M402 : une nouvelle variable vide coupe le jeton.
- M403 : une route d'exercices accepte POST.
- M404 : une nouvelle page échappe au jeton.
- M405 : `/runs/<id>` accepte `..`.
- M406 : `--sections` enlève Glorfindel.
- M407 : `--sections` est ignoré.

### Lots et ordre

| Lot | Qui | Jours |
|---|---|---|
| UI-1 (#205) : le socle, les sections modulaires, les corrections | War Room | 4 à 5,5 |
| UI-1b : l'alias, les textes | Glorfindel | 0,25 |
| UI-1c : le déploiement, `CLAUDE.md`, la feuille de route | General | 0,5 |
| La vérification avant d'agir | Annatar, Gothmog | 1 à 1,5 |
| UI-2 (#206) : les cinq indicateurs | War Room, avec General et Glorfindel pour les définitions | 2 à 3 |
| Finitions (#222) : CSP, README, textes, `--version` | Console | 0,5 |
| Les cartes (#248) : I1F, AL1, C2, A3 | Console | 0,5 |
| UI-1d, optionnel | General et Jonathan | 0,25 |

- UI-1 se déploie seul : sur Imladris, la détection voit tous les composants, et l'alias du jeton suffit.
- Les autres lots sont indépendants, sauf UI-2, qui suit UI-1.
- Imladris est en pré-observation jusqu'au 13/11 environ. Chaque redéploiement se fait avec Jonathan,
  `.envrc` chargé, sur une référence épinglée (`make imladris-start REF=<commit>`, M-3).

## 6. Hors périmètre

- **La place de TO JUDGE** sur la page Glorfindel : à revoir à l'usage.
- **Les boutons de lancement** : par le contrat d'Orodruin, jamais par une route de la console.
  Conçus dans Dagorlad (§7, phase b) : la console écrit une demande, Orodruin juge et lance.
- **Les rôles** : avec le multi-opérateur.
- **Un statut d'Orodruin** : le registre lui garde une place.
- **Les packs d'un SaaS** : la page d'installation en est l'emplacement.
- **Une Content-Security-Policy complète** : `frame-ancestors 'none'`, `connect-src 'self'`,
  `base-uri 'none'` et `form-action 'self'` sont en place depuis #222. Un `script-src` attendra que
  les gestionnaires `onclick` en ligne de la page Glorfindel disparaissent.

## 7. Dagorlad, le terrain d'exercice

Conception du 30/10, session Console, d'après la maquette de Jonathan et de l'orchestre (hors du
dépôt, comme les captures : écran 1, préparer ; écran 2, exercice en cours). **Étape 1, sans code.**
La phase (a) se construit après le choix de Jonathan, et après la fusion de C1 (#80), qui touche les
pages que Dagorlad remplace (`injector.html`, `injector.js`).

**Le nom** (Jonathan, 30/10) : **Dagorlad**, « la Plaine de la Bataille », devant la Porte Noire,
où la Dernière Alliance des Elfes et des Hommes affronta l'armée de Sauron. Annatar est Sauron
déguisé : c'est le terrain où l'on fait face à ses forces. Un nom de lieu, comme Eregion, pour la
page qui réunit deux agents face au troisième ; l'onglet garde le nom seul, le rôle au survol (§0).
Écartés : « Exercises », qui désigne déjà les fenêtres d'exercice du code (`runs/<injecteur>/exercises/`, la
source `exercise`, le canal) ; « Playground », un bac à sable sans conséquence, alors que la
phase (b) fait lancer de vraies attaques.

### Ce que c'est

Une page, `/dagorlad`, qui remplace `/annatar` et `/gothmog`. À gauche, les **cartes rouges** : les
techniques d'Annatar, les pannes de Gothmog. À droite, les **cartes bleues** : Glorfindel, et les
cibles que Celebrimbor a inscrites, avec leur zone et leur mode d'autonomie. Les deux côtés ne se
connaissent pas. L'opérateur tire un fil d'une carte rouge vers une ou plusieurs cartes bleues ; le
serveur dit si chaque fil est valide, et ce qu'on doit en attendre.

| Phase | La page | Elle écrit |
|---|---|---|
| (a) Préparer | un plan et sa simulation | rien |
| (b) Demander | une demande pour Orodruin, qui juge et lance | la demande, jamais sur le cloud |
| (c) Suivre | le run en direct, depuis ses signaux | rien |

```
EREGION  Overview  Glorfindel 3  [Dagorlad]            ● watch · 12s ago  ● Orodruin · armed  07:52 UTC
───────────────────────────────────────────────────────────────────────────────────────────────────────
EXERCISES  Plan only — this page launches nothing. Glorfindel is never told.
RED · TECHNIQUES & FAULTS                                              BLUE · ENROLLED TARGETS
┌ T1110.001 Brute Force: SSH ────┐                                    ┌ GLORFINDEL ● watching ──────┐
│ Atomic · fresh 6d              ●━━━ detected ~2 min · card ━━━━━━━━━│ 12 rules · never told       │
│ non-destructive · ssh-brute-…  │╲                                   └─────────────────────────────┘
└────────────────────────────────┘ ╲━━ detected · isolate alone ━━━━●┌ vm-…-bree  BENCH  HUMAN-ONLY ┐
┌ T1486 Data Encrypted ──────────┐                                   └──────────────────────────────┘
│ DESTRUCTIVE · bench only       ●━━━ type the VM name to run ━━━━━━●┌ vm-…-gondolin BENCH NON-DISR.┐
└────────────────────────────────┘╌╌╌ ✕ zone_forbids: production ╌╌●┌ vm-sentinel PRODUCTION SHADOW┐
┌ vm-shutdown (fault) ───────────┐                                   ┌╌ Entra ID · blind until ID1 ╌┐
│ Chaos Studio · nothing disrupt.●┅┅┅ fault · nothing disruptive ┅┅┅●  (gondolin)
PLAN · 4 wires · 1 refused   ✓ watch live  ? Orodruin unknown here  ✓ enrolled, zone read  ✓ catalog
```

### Les cartes

**Carte rouge** : une entrée du catalogue, technique ou panne.

| Ce qu'elle montre | D'où |
|---|---|
| identifiant, nom, tactique | `technique_catalog.yaml` (`/api/catalog`) |
| injecteur et moteur (Annatar, Atomic Red Team ; Gothmog, Chaos Studio) | le catalogue (`engine`) : une technique est à Annatar, une panne à Gothmog |
| type de cible (`azure_vm`, `azure_storage`, `entra_id`) | le catalogue (`resource_types`) |
| destructive ou non | le catalogue, seul : jamais le navigateur, jamais une demande |
| implémentée ou prévue | le catalogue (`status`) : une entrée prévue est grisée, sans poignée |
| ce qu'on attend : la règle et le délai ; pour une panne, rien de disruptif | voir « Le résultat attendu » |
| dernière preuve et état de sa ligne (`fresh`, `aging`, `stale`, `regressed`, `never`) | la matrice de C1 (`eregion_console/coverage.py`), sur tout ce que l'hôte garde — avec la vue Runs, après la fusion de C1 |

Un injecteur absent laisse ses cartes grisées, avec ce qu'il ajouterait (la page d'installation
d'aujourd'hui, §3, règle 5).

**Carte Glorfindel**, une seule, en tête des bleues : battement de la watch, règles chargées (base et
couche du client), workspaces lus, mode par défaut, lecture seule du déploiement. Elle dit ce que
l'opérateur sait et qu'elle ignore : « never told what the red side plans ». Aucun fil n'y arrive.

**Carte cible** : une ressource inscrite.

| Ce qu'elle montre | D'où |
|---|---|
| nom, l'identifiant au survol | les VM du périmètre du banc (`Scope` d'O0, groupes `rg-celebrimbor*`), lues par l'identité de la console (Reader sur le banc, sur Imladris) |
| inscription et zone (`bench`, `twin`, `production`) | ses tags et ceux de son groupe, lus par la même identité et jugés par `inscription.enrollment`, comme la watch les lit (`TagEnrollment`, H-1) |
| allumée ou désallouée | la même lecture |
| vue par Glorfindel, et depuis quand | la découverte (`AssetRegistry`, Heartbeat) |
| mode d'autonomie effectif, et ce qui le retient | `/api/state` (`autonomy_modes`, `autonomy_holds`, `read_only`) |
| isolée, adresses bloquées | `/api/state` |
| règles qui s'appliquent | les règles liées au backend qui la voit |
| sauvegarde | l'audit (`/api/audit/<vm>`, en cache) |
| dernières preuves sur elle | la matrice de C1 (les runs dont la fenêtre ou le fait de campagne nomment la cible) |

- Une VM du périmètre qui n'est pas inscrite n'a pas de carte : bree, la VM à vraie charge, n'y
  apparaît jamais (H-1, SEC5).
- Un type de cible sans cible inscrite, ou que Glorfindel ne lit pas encore (le journal d'activité,
  Entra ID avant ID1), a une carte en pointillés, sans fil possible.
- Le mode ne se change pas ici : c'est un geste de la page Glorfindel, avec la préparation (L6).

### Le fil : valide ou refusé

**Le navigateur n'envoie que deux identifiants** : celui de la carte rouge, celui de la cible. Le
serveur relit et juge tout le reste : le caractère destructif, la zone, l'inscription, le type.

Le verdict d'un fil est une fonction pure du cœur partagé (`eregion_core/exercise_plan.py`), bâtie sur
`inscription.check_target` : les règles qu'Orodruin applique à chaque injection, sur les données lues
maintenant. D1 tient : la console, Annatar et Gothmog liront la même fonction, sans s'importer. Le
verdict de la console conseille ; celui d'Orodruin, à l'exécution, décide.

**Refus.** Chacun a un code stable et sa phrase, comme `orodruin-check`, et le premier qui tient
l'emporte :

| Code | Refusé quand | Règle |
|---|---|---|
| `unknown_experiment` | l'identifiant n'est pas au catalogue | E1 |
| `not_implemented` | l'entrée est `planned` (une entrée `proven`, mesurée au banc, joue comme une `implemented` : `is_ready`, STM1g) | E1 |
| `wrong_target_type` | la cible n'est pas du type de l'entrée | catalogue |
| `outside_scope` | hors du périmètre du banc (`Scope.check`) | O0 |
| `not_enrolled` | `eregion-target` absent, vide ou d'un autre banc ; zone absente, ou en désaccord avec le groupe | O0 (`enrollment`) |
| `zone_forbids` | une panne en `production` ; une technique destructive, ou que personne n'a déclarée non destructive, en `production` | règle de production (`check_zone`) |
| `no_watch` | aucun battement vivant de la watch, ou celui d'un autre périmètre : tous les fils | V1, SEC5 (`watch_gate`) |
| `no_engine` | une panne dont aucune expérience Chaos Studio ne vise cette VM | les cibles de l'expérience, lues comme `gothmog preflight` les lit |
| `over_cap` | plus d'injections que le plafond d'Orodruin, ou plus de 2 h en tout | `EREGION_MAX_INJECTIONS` ≤ 20, `EREGION_MAX_RUN_S` ≤ 2 h |

**Avertissements.** Le fil reste valide, et sa pastille le dit :
- `typed_name` : une technique destructive, ou dont personne n'a déclaré qu'elle ne l'est pas (A0 :
  un inconnu n'est jamais pris pour inoffensif, comme en production). En (b), le nom de la cible sera tapé.
- `isolated_now` : la cible est isolée, ou des adresses y sont bloquées. Le run mesurerait
  l'isolation, pas la détection (la tâche B, 30/07).
- `not_seen` : Glorfindel ne voit pas la VM en ce moment (désallouée, ou hors de ses workspaces).
  Annatar la démarre avant d'agir. Si elle ne remonte pas, le run finit en `unknown` : c'est un échec
  fermé, jamais un raté.
- `no_rule` : Glorfindel n'a aucune règle pour cette technique sur ce backend. Il est aveugle : le run
  doit finir en `missed`, et la boucle violette proposer une règle.
- `engine_unknown` : une panne dont cet hôte ne lit pas les cibles du moteur (l'image d'Imladris ne porte
  pas Gothmog). Le preflight de Gothmog en décide, sur Orodruin.

L'état du contrat d'Orodruin, inconnu sur cet hôte tant qu'il ne le publie pas (« Ce qui manque
ailleurs »), est dit une fois, dans les vérifications du plan, plutôt que sur chaque fil.

**Jamais sans Glorfindel.** `--without-glorfindel` n'est pas proposé par la page. Un run de
développement reste un geste sur Orodruin.

### Le résultat attendu

Pour chaque fil valide, la pastille et le plan disent ce qu'on doit voir. C'est calculé par le code, à
partir de la configuration : **aucun appel au modèle**, et rien n'est écrit (« Glorfindel reste
aveugle »).

**Une technique.**
- **La règle qui détecte** : les règles de Glorfindel (base et couche du client, sans les règles
  désactivées) de la même technique, liées au backend qui voit la cible. Aucune → `no_rule`.
- **Le délai** : le `expected_latency_s` de la règle, sinon celui du catalogue (P99). À côté, ce qui a
  été mesuré : la médiane des runs détectés de la technique, et le dernier sur cette cible (C1).
- **Ce que fera Glorfindel**, selon le mode effectif de la cible. C'est une enveloppe : ce que ses
  gardes lui permettent au plus, jamais une prédiction de sa décision.

  | Mode effectif | Attendu |
  |---|---|
  | déploiement en lecture seule (Imladris) | il détecte et recommande ; rien n'est exécuté |
  | `human_only`, ou `non_disruptive` retenu par la préparation | une carte à juger ; un humain agit |
  | `non_disruptive`, prête | il isole ou bloque seul si chaque garde passe (confiance, signal caractérisé et attribué, télémétrie lue, tirages d'accord), puis vérifie sur Azure ; sinon une carte qui nomme la garde |
  | `non_disruptive`, prête, toutes les règles de la technique plafonnées (RDW1 : `ransomware-disk-write`) | un instantané seul au plus, puis une carte : la carte du plafond propose l'isolement, approuvable en un clic, jamais exécuté seul (« snapshot alone · card ») |
  | zone `production` | l'enveloppe de son mode : Glorfindel ne lit pas encore la zone ; J1 y forcera le mode ombre (détection seule) |

  Une action destructive (restaurer) n'est jamais autonome, quel que soit le mode. Pour une technique
  destructive, la ligne le rappelle : T1486 donne au plus un instantané depuis RDW1 (le plafond de
  sa règle ; une isolation et un instantané avant, ou pour une règle sans plafond), la restauration
  attend un humain.
- **L'historique de la paire**, par la matrice de C1 : l'état de la ligne, les dix derniers résultats,
  le dernier temps pour contenir.

**Une panne** : rien de disruptif. Glorfindel ne doit ni isoler ni bloquer sur ce bruit (G0, G1).
L'état normal est relu avant et après (les sondes de Gothmog : `vm-running`, `guest-agent-ready`,
`heartbeat`), et le retour est vérifié, avec son temps (G3).

### Les trois phases

#### (a) Préparer, en lecture seule

- La page charge les deux colonnes (`GET /api/dagorlad/board`). À chaque fil tracé, elle demande le
  plan (`GET /api/dagorlad/plan?wire=<carte rouge>@<cible>&wire=…`). Deux GET : aucune route POST
  n'est ajoutée, et M403 le tient déjà pour les routes d'exercices.
- **Le plan**, le panneau du bas, donne :
  - les fils valides, ceux qui portent un avertissement, ceux qui sont refusés ;
  - ce qu'Orodruin vérifiera avant d'agir (son contrat armé, la watch vivante, l'inscription relue,
    le catalogue qui décide du destructif) ;
  - l'ordre des fils, la durée totale, et les fenêtres d'exercice qui s'ouvriraient.
- **La simulation**, c'est ce plan rejoué sur les mêmes gardes, avec les données de maintenant :
  aucun appel à Orodruin, aucune fenêtre ouverte, aucun appel au modèle. Ce n'est pas un essai à
  blanc d'Annatar (`--dry-run` tourne sur Orodruin).
- Les fils tracés restent dans le navigateur (`localStorage`, une commodité de l'opérateur), jamais
  sur le serveur.
- La bannière le dit : « Plan only — this page launches nothing. » Les boutons de la maquette
  (« Request run from Orodruin », « Save as campaign ») n'existent pas en (a).
- **Le tracé** : on tire une poignée à la souris, ou, au clavier, on choisit une carte rouge puis
  des cibles. Les courbes sont un SVG calculé par la page, à partir de ses seuls nombres.
- **Ce qui vient du dehors** : un nom de VM, un tag, un champ de rapport. Tout passe par `esc` (#254).
  Chaque geste nomme son action par le répartiteur (`data-on-*`, la table `ACTIONS`, #257).

#### (b) Demander : une demande écrite pour Orodruin

- **La console n'appelle jamais le cloud pour lancer.** Elle écrit une demande. Orodruin la lit,
  vérifie son contrat (`armed`), relit l'inscription et la zone à chaque injection (O0), et lance
  avec sa propre identité. S'il refuse, il le dit avec les mêmes codes.
- **Ce que porte une demande** :
  - un identifiant et son heure ;
  - pour chaque fil : l'expérience, la cible, son rang.

  Jamais un nom tapé : la console n'en garde aucun (le point suivant).

  Rien d'autre : ni zone, ni « destructive », ni résultat attendu, ni mode de la cible. Orodruin
  recalcule tout. Annatar et Gothmog restent aveugles à Glorfindel, comme Glorfindel l'est à eux (la
  boucle aveugle, 30/06).
- **Un fil destructif exige le nom de la cible, tapé dans la commande, jamais dans la console**
  (relecture 5.5 de #338, 30/10). La commande **affiche les fils de la demande**, puis fait taper à
  l'opérateur, sur son poste, le nom de la cible de chaque fil destructif (le nom de la VM, tel
  qu'Azure l'écrit) ; Orodruin le compare au nom qu'il lit de la cible. Un nom tapé que la console
  aurait gardé ne prouverait rien : une demande forgée sur un Imladris compromis passerait sous le geste
  humain sans être vue. La page peut montrer ce qui sera demandé, elle ne le recueille pas.
- **Une fenêtre d'exercice par fil.** L'injecteur l'ouvre quand il touche sa cible, comme
  aujourd'hui. Elle porte l'identifiant de la demande : c'est ce qui relie le fil à son run.
- **Les fils tournent l'un après l'autre** (Jonathan, 30/10, question 2), dans l'ordre où ils sont
  tirés, une fenêtre à la fois, comme le runner de campagne d'Annatar. Un seul run vit à la fois, et
  le temps pour contenir n'est mêlé à rien. Il en découle trois règles :
  - **une panne et une technique ne se chevauchent jamais sur une VM** (X1, l'attaque pendant une
    panne, est en 1.x). Après une panne, la technique part quand le retour de la VM est vérifié. Elle
    n'attend pas la fin de la grâce : BL1 rattache d'abord une détection à son incident (`taken`),
    et elle ne passe donc jamais pour une panne prise pour une attaque ;
  - **un fil dont la VM a été isolée** par un fil précédent attend sa levée, par un humain ou par la
    reprise, jusqu'à un délai. Ensuite il est sauté, et c'est dit. Un injecteur ne défait jamais ce
    que Glorfindel a fait ;
  - **le plafond d'Orodruin** (20 injections, 2 h) porte sur la demande entière.

  Écarté : en parallèle d'une VM à l'autre, plus rapide, mais plusieurs fenêtres vivantes à la fois.
- **« Stop all »** passe par l'arrêt d'urgence d'Orodruin (`orodruin-kill`). Il révoque l'identité,
  annule le chaos, arrête la VM et ferme les fenêtres. La console ne peut pas révoquer une identité,
  et ne doit pas le pouvoir. Le bouton donne donc la commande, puis :
  - ce qu'elle arrêtera : les fenêtres vivantes et leurs cibles ;
  - ce qui restera en vol (M-1).
- **Le transport : une commande portée par l'opérateur** (Jonathan, 30/10, question 1). La console
  écrit la demande dans son propre répertoire (`~/.eregion/console/requests/`, hors de `runs/` et
  de `~/.glorfindel/`), et donne une commande : `make orodruin-exercise REQUEST=<id>`. Elle part du
  poste de l'opérateur, comme les autres cibles d'Orodruin : elle tire la demande de l'hôte de la
  console (sur Imladris, par SSH, comme `make imladris-*`), l'affiche, fait taper les noms (le point
  précédent), puis la copie sur Orodruin par SSH, comme `orodruin-push`, et l'y lance. À la fiche de
  DG-b d'en fixer le détail. Ce choix garde trois choses :
  - rien de neuf dans le canal ;
  - aucun droit de plus pour l'identité d'Imladris, qui reste un observateur ;
  - un geste humain entre la console et Orodruin.

  « Stop all » est aussi une commande (`make orodruin-kill`). Écarté : un conteneur de demandes, où
  l'identité d'Imladris aurait pu faire agir Orodruin.
- **Le modèle de menace** : la console devient une page qui fait agir sur le cloud. Sa frontière (la
  première) le dira au lot de la phase (b), avec ce qui le tient : le jeton, l'origine et le corps
  JSON de SEC1 ; le contrat d'Orodruin, l'inscription, la zone et le nom tapé.

#### (c) Suivre, en direct

Chaque fil devient une ligne de la chronologie (écran 2), tirée de ce qui arrive déjà sur l'hôte :

| Étape | D'où |
|---|---|
| demandée | la demande, sur l'hôte de la console ; acceptée ou refusée, Orodruin le dit à l'opérateur dans la commande portée, et la page le voit quand la première fenêtre arrive |
| lancée : la fenêtre et son run | la fenêtre d'exercice (tirée du canal sur Imladris), qui porte l'identifiant de la demande |
| T0 | le début de la fenêtre en direct ; à la fin, l'heure de l'attaque du rapport de run |
| détectée, et quand | un cycle de la watch sur la cible dans la fenêtre (`covering_runs`), ou une détection livrée au run (canal retour) |
| la décision | ce cycle : action, confiance, mode, la garde qui l'a retenue |
| contenue, vérifiée sur Azure | le cycle exécuté et vérifié ; l'isolation ne compte que si elle tient (BL1 : aucune carte de la réaffirmation ne la dit disparue ou contournée dans les 15 min après la relecture, ou jusqu'à sa levée) |
| la carte | les cartes qui portent ce run (`exercise_run`), et le lien vers TO JUDGE |
| le verdict | le rapport du run, tiré sur l'hôte (#193) |

- **Les mesures du run** suivent les définitions de BL1 (`analysis/containment.py`) : le temps pour
  contenir, la part contenue seule, et les actions disruptives à tort pendant une panne (« une
  panne prise pour une attaque »).
- **Les mêmes fonctions** servent les indicateurs : `run_report.timeline` de C1. Un run ne se mesure
  pas autrement sur cette page que sur l'accueil.
- **Les cartes bleues** prennent l'état de leur cible : isolée et vérifiée, une carte à juger.
- **Rien n'est écrit** en (c) : comme les pages d'aujourd'hui, elle ne fait que lire.

### La vie d'un fil

Décidée par Jonathan le 30/10, question par question. Tirer un fil ne lance rien : on en tire autant
qu'on veut, plusieurs vers une même cible compris, puis **un seul geste, « Lancer », fait partir tous
les fils du plan** en une demande, l'un après l'autre.

| État | Ce qu'on voit | Ce qu'on peut faire |
|---|---|---|
| **Brouillon** (phase a) | le fil, son verdict et ce qu'on doit en attendre | le retirer par le ✕ de sa pastille, sur le tracé, ou de sa ligne du plan ; « Clear wires ». Re-tirer une paire déjà tirée ne la retire pas : la page dit « already drawn » |
| **Demandé, en cours** (b, c) | les fils figés en une demande `r-…`, leur rang ; chacun dit où il en est (en file, lancé, détecté, contenu) | rien sur un fil : ils sont verrouillés jusqu'à la fin de la demande, et l'on n'en tire pas d'autres. Pour arrêter, « Stop all », l'arrêt d'urgence d'Orodruin, arrête tout. La console n'a pas de canal pour dire à Orodruin de sauter un fil (la commande portée, question 1) |
| **Fini** (c) | les fils déverrouillés gardent leur dernier résultat sur la pastille (« ✓ detected +1m47 · contained 2m31 », « ✗ missed ») et un lien « run ▸ » vers Runs | les retirer, en ajouter, tout effacer, ou **relancer la même demande** d'un geste — ce qui garde la dernière preuve sous 30 jours |

Écartés : des fils figés avec un brouillon de la demande suivante à côté (deux états mêlés sur le
tableau) ; retirer un fil encore en file (il faudrait un canal vers Orodruin) ; des fils qui
disparaissent ou pâlissent une fois la demande finie ; sélectionner un fil puis le supprimer.

### Les drills

Un **drill** : des attaques et des pannes tirées vers des cibles, qu'on garde et qu'on rejoue. C'est
un exercice qu'on répète pour rester prêt, et qui garde la dernière preuve sous 30 jours. Son
exécution reste une **demande** (`r-…`), et chacun de ses fils, un run.

Le mot (Jonathan, 30/10, sur une analyse hors du dépôt). Écartés :
- « jeu » : ludique en anglais (« game »), l'écueil de « Playground » ;
- « campagne » : aujourd'hui une exécution, et liée à Annatar ;
- « muster » : peu connu.

Les cinq décisions, prises une à une le 30/10 :

1. **Un objet de l'instance**, distinct d'Annatar et de Gothmog, avec un nom et un auteur :
   l'opérateur, Annatar ou Eregion. Son format vit dans le cœur partagé (D1), comme le verdict
   d'un fil.
2. **En couches**, comme les règles depuis P1 :
   - **livrés** : `drills/<nom>.yaml` dans le dépôt, relus en PR — les drills de référence ;
   - **instance** : ceux du client, dans le répertoire propre à la console (`~/.eregion/console/drills/`),
     **hors de `~/.glorfindel/` et de `runs/`** — un drill porte le plan rouge, que la décision ne
     lit jamais (« Glorfindel reste aveugle ») —, jamais écrasés par une mise à jour, comme la couche
     de règles du client (en SaaS, le magasin du tenant). Dagorlad les enregistre (« Save as
     drill »), les liste et les charge sur le tableau ;
   - **session** : le brouillon, dans le navigateur (déjà le cas) ;
   - **export** : le même YAML, pour Git chez le client, le jumeau, ou proposer un drill à la base.

   L'enregistrement est la première écriture de Dagorlad. Elle tient dans la frontière de la
   console (SEC1 : jeton, origine, corps JSON) et n'écrit qu'un fichier de l'instance, jamais sur le
   cloud.
3. **Les campagnes d'Annatar deviennent des drills dont Annatar est l'auteur.**
   - Son planificateur propose : « Ask Annatar for a drill » trace une chaîne en brouillon sur le
     tableau. L'opérateur la corrige, la lance, la garde.
   - Rejouer relance la même chaîne, et D-2 compare deux demandes du même drill.
   - `annatar campaign plan` et `run` continuent, en écrivant un drill et une demande ; les
     manifestes déjà écrits restent lisibles (l'index de D-2, la vue Runs).
   - La boucle reste aveugle : le planificateur lit le catalogue et la cible, jamais les règles ni
     les modes de Glorfindel.
4. **Les cibles** : par nom dans un drill du client, par sélecteur (zone, rôle) dans un drill livré.
   Jamais par l'identifiant de la ressource, qui change quand Celebrimbor reconstruit le banc. Au
   lancement, la console résout un sélecteur en VM inscrites et montre la liste ; Orodruin rejuge
   chaque fil.
5. **Le partage** : un drill appartient à l'instance. Son auteur et sa dernière modification sont
   notés, tous les opérateurs le voient, le lancent et le modifient. Des drills privés attendront les
   rôles (1.x), comme le veut le choix assumé de la console : un jeton, tous les droits.

Lancer un drill : `make orodruin-exercise DRILL=<nom>`, ou la demande que Dagorlad prépare.

**Les cibles d'un sélecteur ne sont jamais choisies à ta place** (Jonathan, 03/11, sur une page de
schémas : les trois options, une VM, toutes, un tag de rôle). Le sélecteur est la zone seule ; aucun
tag de rôle n'existe.
- **Rien ne démarre tout seul.** Charger un drill pose des fils sur le tableau, rien de plus. Une
  attaque ne part qu'après trois gestes humains : écrire la demande, la porter sur Orodruin (avec les
  noms tapés et le « [y/N] »), et le jugement d'Orodruin. Un rejeu automatique n'est pas prévu.
- **Un drill de l'instance** (cibles par nom) se pose tel qu'il a été gardé.
- **Un drill livré** (cibles par sélecteur) se pose **sans cible** : chaque fil « à poser » montre
  les VM inscrites de sa zone, un bouton par candidate et un bouton « toutes ». La VM exercée le
  moins récemment pour cette technique est un indice, jamais un choix. La demande ne s'écrit pas tant
  qu'un fil n'a pas de cible.
- **En CLI, la même règle** : `make orodruin-exercise DRILL=<nom>` ; pour un drill livré,
  `TARGETS=vm-a,vm-b` ou `TARGETS=all`. Sans `TARGETS`, la commande refuse et liste les candidates
  de chaque fil. Chaque fil prend dans `TARGETS` les VM de sa zone ; un nom candidat d'aucun fil est
  refusé.

Écartés : une VM choisie par défaut (par ordre alphabétique, ou par rotation) — un choix caché,
jamais parfait ; toutes les VM par défaut — un drill de 3 fils sur 3 VM fait 9 fils et touche tout
le parc ; un tag de rôle — il touche l'infra et retarde DG-d, il peut venir plus tard affiner les
candidates.

### Glorfindel reste aveugle

Une demande n'entre jamais dans ce que lit la décision. Ce qui le tient :
1. **La demande n'est jamais là où la watch lit.** Elle n'est ni dans `runs/` (signaux, journaux de
   debug), ni dans `runs/<injecteur>/exercises/`, ni dans `~/.glorfindel/` (état, escalades), ni dans la mémoire.
   Elle a son propre répertoire, celui de la console : `~/.eregion/console/` (`requests/`,
   `drills/`). Pas `~/.eregion/` entier : il porte aussi `analysis/`, que la watch monte en écriture,
   `teams/`, `cosign/`, `h0_known_hosts`, `host-backups/`. Ce qui l'établit :
   - aucun module de `glorfindel/` ne nomme ce répertoire — déjà en place :
     `test_glorfindel_never_names_the_consoles_own_directory` ;
   - DG-b, construit : seul le service de la console monte `~/.eregion/console/` ; aucun service watch
     ni bot ne monte `~/.eregion` ni ces sous-répertoires (`test_profiles.py`,
     `test_only_the_console_mounts_its_own_directory`) ;
   - un cycle de `decide` rejoué avec une demande présente envoie au modèle le même message, à l'octet
     près (`test_dagorlad_blind.py`, M2104).
2. **Le résultat attendu n'est écrit nulle part.** Il est calculé à la demande de la page, sans
   appel au modèle. Il ne part ni dans la demande, ni dans la fenêtre, ni dans un fichier.
3. **Glorfindel apprend l'exercice comme aujourd'hui**, par la fenêtre que l'injecteur ouvre en
   touchant sa cible. La fenêtre ne sert qu'à étiqueter le cycle (`exercise`) : l'étiquette n'abaisse
   aucune garde, et le modèle ne la voit pas (B2). Elle ne porte que l'identifiant de la demande,
   rien de ce que la demande attend.
4. **La console n'avertit pas la watch** : ni route, ni signal.
5. **Le raisonnement ne change pas** : ni `_SYSTEM_PROMPT`, ni `few_shot_examples.yaml`, ni
   `_build_user_message()`.

**Mutants**, ajoutés par la phase qui les introduit :
- la demande écrite sous `runs/` ;
- le résultat attendu écrit dans la fenêtre ;
- un champ de la demande dans le message du modèle ;
- un fil destructif accepté sans nom tapé ;
- le verdict lu dans la requête du navigateur ;
- une panne acceptée en `production`.

### Ce que deviennent les pages Annatar et Gothmog

**Un onglet Runs dans Dagorlad** (Jonathan, 30/10, question 3, choisie sur une page de schémas et
de pour et contre). `/dagorlad` a deux vues :
- **Board** (`/dagorlad`) : les fils, le plan, le run en cours (phases a à c). Le tableau entier tient
  à 1440 × 900 sans défiler : rouges, fils, bleues et plan ;
- **Runs** (`/dagorlad?view=runs`) : les fenêtres et les campagnes des deux injecteurs, dans une
  liste, avec un filtre par injecteur et leur détail d'aujourd'hui (cycles, cartes, rapport, sondes,
  canal retour). Une demande qui mêle une technique et une panne y reste ensemble. Un run fini quitte
  le Board et arrive ici.

Les adresses, jusqu'à la 1.0 comme `/atelier` :
- `/annatar` mène à `/dagorlad?view=runs&injector=annatar`, et `/gothmog` de même ;
- `/runs/<id>` mène à `/dagorlad?view=runs&run=<id>`, et `?campaign=<id>` se garde.

L'en-tête n'a plus que trois onglets : Overview, Glorfindel, Dagorlad. Dagorlad est actif si Annatar
ou Gothmog l'est ; grisé, il mène à la page d'installation. Le catalogue ne s'affiche qu'une fois, en
cartes rouges, et une carte rouge mène à son dernier run dans Runs.

Écartées : l'historique sous le tableau (il passe sous le bas de l'écran, et la page saute à chaque
rafraîchissement) ; garder les deux pages (cinq onglets, le catalogue deux fois, une demande mixte
lue sur deux pages).

### Ce qui manque ailleurs (routé à l'orchestre)

- **Orodruin** :
  - publier le verdict de son contrat (`armed` ou `passive`, les codes, l'heure ; ni abonnement, ni
    identifiant) là où la console le lit. Sans cela, la page dit « Orodruin: unknown here ». C'est la
    place que le registre lui gardait (§6) ;
  - en (b), lire une demande, la juger avec les mêmes codes, publier son statut.
- **Annatar et Gothmog**, en (b) :
  - lancer depuis une demande, dans le run unifié de C1 ;
  - écrire l'identifiant de la demande dans la fenêtre ;
  - comparer le nom tapé.
- **Gothmog** : rendre lisibles, sans Orodruin, les VM que vise chaque expérience (pour `no_engine`).

### Questions à Jonathan

Posées une à une. La réponse est reportée ici avec sa date.

1. **Le transport de la demande** (phase b) : une commande que l'opérateur porte sur Orodruin, ou un
   conteneur de demandes dans le compte du canal ? **La commande portée** (30/10).
2. **L'ordre des fils d'une demande** : l'un après l'autre, ou en parallèle d'une VM à l'autre ?
   **L'un après l'autre** (30/10).
3. **L'historique** (fenêtres, campagnes) : un onglet dans Dagorlad, sous le tableau, ou les deux
   pages gardées en historique ? **Un onglet Runs** (30/10).

### Lots

| Lot | Contenu | Après |
|---|---|---|
| DG-a | `/dagorlad` en lecture seule : Board (tableau, plan, simulation) et Runs (les listes d'aujourd'hui, les deux injecteurs ensemble) ; `eregion_core/exercise_plan.py` ; redirections ; tests sans Azure ni modèle, mutants | C1 fusionné, pour Runs et les redirections |
| DG-b | la demande, le nom tapé, « Stop all » ; Orodruin, Annatar, Gothmog ; le modèle de menace | DG-a, la question 1, BL1 |
| DG-c | le suivi en direct | DG-b, BL1 |
| DG-d | les drills : leur format (cœur partagé), « Save as drill », la liste et le chargement dans Dagorlad, `make orodruin-exercise DRILL=`, les premiers drills de référence | C1, DG-b |
| DG-e | Annatar : `campaign plan` et `run` écrivent un drill et une demande ; « Ask Annatar for a drill » dans Dagorlad | DG-d, avec la session Annatar |

### Construit : le Board (DG-a, première partie, 30/10)

- **Le cœur** : `eregion_core/exercise_plan.py`, le verdict d'un fil (`judge`) et d'une demande (`plan`,
  les fils dans l'ordre tracé, une fois par paire, refusés au-delà des plafonds d'Orodruin), bâti sur
  `Scope.check`, `enrollment` et `check_zone` d'O0. Les cibles se lisent par
  `inscription.TagEnrollment.vms` : les VM des groupes du banc, avec leurs tags et ceux du groupe, par
  l'identité de la console, en cache une minute ; une lecture en échec est dite, jamais un banc vide.
- **La console** : `eregion_console/board.py` (cartes, avertissements du côté de Glorfindel, attendu),
  `GET /api/dagorlad/board`, `GET /api/dagorlad/plan` (100 fils au plus), la page `/dagorlad`
  (`dagorlad.html`, `dagorlad.js`). Les règles sont celles que la watch charge, base et couche du
  client : sans backend configuré, aucune n'est active, et chaque fil d'une technique dit « no rule ».
- **La page** : on choisit une carte rouge puis une ou plusieurs cibles (au clavier aussi), ou l'on
  glisse sa poignée sur une cible. Les fils sont un SVG calculé par la page, leurs pastilles ne se
  chevauchent pas. Le panneau du plan liste chaque fil, son rang, son verdict ou ce qu'on doit
  attendre, ses avertissements, et un ✕ pour le retirer — sur sa pastille comme sur sa ligne ; re-tirer
  une paire ne la retire pas (« already drawn »). Les fils restent dans le navigateur
  (`localStorage`). Rien du dehors n'est écrit brut, chaque geste passe par le répartiteur
  (`data-on-*`, la table `ACTIONS`) ; le lecteur (`scripts/console_escaping.py`) lit la page.
- **Vérifié dans Chromium** (chrome-headless-shell, console locale sur un HOME jetable, cibles, règles
  et watch remplacées, une VM au nom piégé `<img onerror>`) à 1440 et 1600 px : six fils tirés, cinq au
  clic et un à la souris ; aucune erreur JS, aucune violation de CSP, aucune image injectée.
- **La relecture 5.5 (30/10)** a fait corriger :
  - une technique au caractère destructif non déclaré demande aussi le nom tapé (A0) ;
  - une zone hors des trois (« Production », « prod ») est épinglée par un test ;
  - `isolated_now` et la carte d'un déploiement en lecture seule sont testés ;
  - la page suivante d'une liste ARM n'est suivie que vers ARM ;
  - le plafond en nombre est testé (le temps vient d'abord) ;
  - la carte de Glorfindel sans âge de battement, et « MAY RUN · ? » pour une panne au moteur illisible.

  Mutants M2000–M2004.
- **Mutants M1980–M1994** (`tests/unit/test_exercise_plan.py`, `test_console_dagorlad.py`) : la règle de
  production sautée, le caractère destructif pris pour faux, un fil sans watch, une cible non inscrite
  ou hors du périmètre, une entrée prévue, une panne hors des cibles de son moteur, le nom à taper
  oublié, les plafonds ignorés, une carte pour une VM non inscrite, un déploiement en lecture seule
  montré capable de contenir, la route du plan qui accepte POST, une action hors de la table de la
  page, un nom de VM écrit brut, une technique sans règle non dite aveugle.

### Construit : la fin de DG-a (#347, 30/10)

- **La vue Runs**, `/dagorlad?view=runs` : la page des injecteurs d'avant, commune aux deux. Les
  fenêtres d'exercice et leur détail (cycles, cartes, rapport du run, sondes d'une panne, canal
  retour), les campagnes et la matrice de couverture de C1 (techniques puis pannes, comptées à part).
  Un filtre, de simples liens (`?injector=annatar|gothmog`), en garde un ; sans lui, les deux. Un lien
  vers un run reste dans les Runs (`?view=runs&run=`). Grisée quand ni Annatar ni Gothmog n'a de run
  sur l'hôte : ce qu'ils ajouteraient.
- **Les adresses** : `/annatar` et `/gothmog` mènent aux Runs filtrés sur leur injecteur, la requête
  gardée (308, jusqu'à la 1.0) ; `/runs/<id>` mène aux Runs (302). Les vues ont leur bande, Board | Runs.
- **L'en-tête** : trois onglets, Overview, Glorfindel, Dagorlad. Dagorlad est grisé quand aucun
  injecteur n'est installé ici.
- **La dernière preuve** sur chaque carte rouge du Board, lue dans la matrice de C1 : son état (fresh,
  aging, stale, REGRESSED, no proof, never run) et l'âge de sa dernière preuve.
- **Mutants M1995–M1999** : `/annatar` qui ne mène plus aux Runs, la redirection qui perd sa requête, un
  lien de run qui ouvre le Board, une carte rouge sans sa preuve, l'en-tête qui garde l'onglet
  d'Annatar. M404 suit la nouvelle page.
- **La relecture 5.5 de #353** : une matrice illisible donne « proof unreadable » sur les cartes, avec
  son message, jamais « never run » (A0, M2005) ; la redirection ne recopie ni `view` ni `injector`, et sa
  cible commence toujours par `/dagorlad?` (test).

### Construit : la demande (DG-b, #348, 30/10)

Le détail d'Orodruin est dans [`orodruin-contract.md`](orodruin-contract.md), « La demande de
Dagorlad » ; le pas à pas, dans [`docs/operations.md`](../operations.md).

- **La demande** (`eregion_core/exercise_request.py`, D1) porte un identifiant (`r-<heure UTC>-<6
  hex>`) et son heure ; pour chaque fil, l'expérience, la cible et son rang. Rien d'autre. Une seule
  fonction la lit, `read`, et refuse tout champ en plus ou manquant. Les noms tapés vivent à part
  (`<id>.typed.json`, `read_typed`) : la demande n'en porte jamais.
- **La console l'écrit** : `POST /api/dagorlad/requests`, derrière SEC1 (jeton, origine, corps JSON).
  - Le navigateur n'envoie que l'expérience et la cible de chaque fil.
  - Les fils sont jugés par `exercise_plan` ; un fil refusé, rien n'est écrit.
  - La demande va dans `~/.eregion/console/requests/`, mode 600, et nulle part ailleurs.
  - Seul le service de la console monte `~/.eregion/console` ; Imladris crée le répertoire avant compose
    (`imladris-start`, `deploy.sh`).
  - La page dit « Request run from Orodruin », puis donne la commande et les fils dont le nom sera
    tapé. Elle ne recueille aucun nom. Les fils restent figés jusqu'à « New plan ».
- **La commande portée** : `make orodruin-exercise REQUEST=<id> [DRY_RUN=1] [REQUEST_FROM=local]`.
  - Elle tire la demande d'Imladris par SSH, clé d'hôte vérifiée, et la relit.
  - Elle l'affiche fil par fil et fait taper le nom de chaque cible destructive, technique ou panne,
    ou non déclarée (A0).
  - Elle la copie sur Orodruin et l'y lance.
  - Testée avec de faux `ssh` et `scp`.
- **Orodruin juge et lance** (`eregion_core/exercise_runner.py`).
  - Le jugement porte sur le contrat, les codes de la console sur ce qu'il lit maintenant, et le nom
    tapé comparé au nom qu'il lit (`typed_name`). Un fil refusé, rien ne part.
  - Les fils partent l'un après l'autre. Avant chacun : le plafond restant à la demande entière, la
    watch, la cible rejugée. Une VM dont la panne n'a pas vérifié son retour est sautée ; une VM
    isolée est attendue, puis sautée. Jamais levée.
- **Les injecteurs** lancent depuis une demande, dans le run unifié de C1 : `annatar wire`,
  `gothmog run --request --target`. L'identifiant de la demande est écrit dans la fenêtre, le journal
  d'Orodruin et le rapport. `gothmog targets` lit sans Orodruin les VM que vise chaque expérience
  (`no_engine`).
- **Orodruin publie** son verdict (`armed` ou `passive`, les codes, l'heure) et le statut de chaque
  demande, sous `orodruin/` dans le canal des fenêtres. La watch d'Imladris les tire dans `runs/orodruin/`,
  chaque blob relu contre sa forme. La console les montre ; sans eux, « Orodruin: unknown here ».
- **« Stop all »** donne `make orodruin-kill`, les fenêtres ouvertes qu'il fermera et leurs cibles,
  ce qui marque encore (la grâce) et ce qui reste en vol (M-1). La console ne révoque rien. **Depuis STP1**
  (#2053) : un run confiné à son abonnement dédié (STS1, `confinement` = `stratus-subscription`, sa cible
  `/subscriptions/<id>`) dit « dedicated subscription », jamais l'identifiant (`board.stop_target`). Les deux
  ensemble décident : le confinement de la fenêtre, lu par `confinement_of` (inconnu ou pas une chaîne : aucun),
  et la cible exactement la portée d'un abonnement, la casse à part. La forme seule ne suffit jamais ; dans une
  telle fenêtre, une cible qui n'est pas cette portée garde son nom : une VM n'est jamais dite abonnement. Un
  run sans confinement garde son nom de VM, à l'octet ; la ligne de grâce suit la même règle. Tests
  `tests/unit/test_console_dagorlad_request.py` ; mutants M6254, M6255, M3124, M3125, `scripts/mutants/STP1.py`.
- **La vue Runs** le dit de même **depuis STP2** (#2057) : l'API donne, pour chaque fenêtre,
  `target_names`, le nom de chaque cible tel que « Stop all » le dit (`board.stop_target`). La ligne de la
  fenêtre, le titre du chip NOT ENROLLED, le survol de la ligne et le détail disent « dedicated
  subscription » ; au survol, une VM garde son identifiant complet, à l'octet. Un nom absent, vide ou qui
  n'est pas une chaîne (un hôte d'avant) : le dernier segment, comme avant (`targetName`, `targetTip`). Le
  chip NOT ENROLLED lui-même vient du contrôle d'inscription de la console (`is_enrolled`, par tags) et
  apparaissait encore sur un tel run, alors que pour la watch l'abonnement dédié vaut inscription (STS1) :
  STP3 le retire (ci-dessous). Tests `tests/unit/test_console_exercises.py` ; mutants M2218–M2223,
  `scripts/mutants/STP2.py`.
- **Les détections du canal de retour** le disent aussi **depuis STP3** (#2060) : l'API
  (`GET /api/channel/detections/<run>`) donne à chacune `resource_name`, nommée par `board.detection_target`
  comme « Stop all » nomme la cible de la fenêtre qu'elle est (la casse et une barre finale à part) :
  « dedicated subscription » pour un run confiné à son abonnement dédié, sinon son propre dernier segment. Seule
  une cible de la fenêtre peut être dite abonnement : une détection sur un autre abonnement, ou sans fenêtre lue
  pour le run, garde son identifiant. Ce que la watch a signé n'est pas touché (`detection`). La page lit ce nom
  (`detectionName`) ; sans lui (un hôte d'avant), le dernier segment. Le dernier segment d'une cible se lit
  au-delà d'une barre finale, comme le serveur le lit (`lastSegment`) : une VM `/…/vm-a/` se dit vm-a, son
  identifiant complet au survol. Tests `tests/unit/test_console_exercises.py`,
  `tests/unit/test_console_signed_detections.py` ; mutants M2224–M2229, `scripts/mutants/STP3.py`.
- **L'abonnement dédié vaut inscription** dans la vue Runs **depuis STP3** (#2060), comme pour la watch
  (STS1) : la console reçoit `EREGION_STRATUS_SUBSCRIPTION` et `EREGION_PROTECTED_SUBSCRIPTIONS`, les mêmes
  variables que la watch (`docker-compose.yml`, aucune ligne de `host.env` en plus), et appelle le code de la
  watch sans le recopier (`board.dedicated_enrollment` : `engine_exercise.config()` puis `Enrollment`). Une
  cible égale à l'abonnement dédié, la casse à part, est inscrite **dans un run confiné à son abonnement
  dédié** (`confinement: stratus-subscription`), la même condition que son nom (`board.stop_target`) : une
  fenêtre qui nomme l'abonnement dédié sans y être confinée (aucun confinement, ou `vm`) n'est pas un exercice
  du moteur pour la watch (`window_not_stratus`) et reste Not enrolled (la relecture de STP3). Une VM garde son
  contrôle par tags (`is_enrolled`). Une config absente, illisible ou refusée (pas un GUID, égale à
  `AZURE_SUBSCRIPTION_ID` ou à un abonnement protégé, N8) n'inscrit rien : le chip NOT ENROLLED reste, le côté
  sûr. Aucun des deux identifiants n'est rendu, ni par la page, ni par l'API, ni au survol. **La limite** : la
  watch demande deux conditions de plus à la fenêtre du moteur (`engine_exercise._stratus`) : une seule cible,
  et le kind `technique`. Le chip ne les lit pas : une fenêtre confinée à l'abonnement dédié qui a plusieurs
  cibles, ou un autre kind, y est dite inscrite alors que la watch la rend `real`. Et la console compare la
  cible à l'abonnement dédié la casse à part, la watch à l'égal exact (`window.get("targets") == [target]`).
  Aucun écart en pratique : le runner du moteur n'ouvre que des fenêtres d'une cible, écrite en minuscules, de
  kind `technique` (`annatar/runner/engine.py`, `open_window`). Tests `tests/unit/test_console_exercises.py`,
  `tests/unit/test_glorfindel_host.py` ; mutants M2248, M2249, M2304.
- **Le modèle de menace** : la frontière de la console et celle d'Orodruin
  ([`modele-de-menace.md`](modele-de-menace.md), pages 1 et 5).
- **Mutants M2010–M2039**, tous attrapés. Tests :
  - `test_exercise_request.py`, `test_console_dagorlad_request.py`, `test_makefile_exercise.py` ;
  - `test_exercise_runner.py`, `test_annatar_wire.py`, `test_gothmog.py`, `test_orodruin_word.py` ;
  - `test_exercise_e2e.py` : une demande de la console aux deux injecteurs, sur les faux.
- **Reste pour le banc, avec Jonathan** : le premier exercice réel, et le blob `orodruin/` tiré par Imladris.
  Avant, `make imladris-cd-install` : le CD d'Imladris garde sa copie de `deploy.sh`.
- **Glorfindel reste aveugle, prouvé** (relecture de DG-b) : `tests/unit/test_dagorlad_blind.py` rejoue
  `_build_user_message()` avec une demande, ses noms tapés, son statut et le verdict d'Orodruin
  présents (`~/.eregion/console/requests/`, `runs/orodruin/`). Le message est le même, à l'octet
  près. Le mutant M2104 y glisse la demande, et le test l'attrape.

### Construit : le suivi en direct (DG-c, #349, 31/10)

- **La lecture** : `eregion_console/follow.py`, des fonctions pures, servies par la route que DG-b
  avait posée, `GET /api/dagorlad/requests/<id>`. Elle rend en plus les fils de la demande écrite ici
  (un rechargement retrouve la demande), sa phase et la chronologie de chaque fil. Aucune route, aucun
  canal, aucun fichier nouveau : rien n'est écrit (un test compare tout l'arbre de l'hôte avant et
  après), et la watch n'apprend rien. Ce qu'elle lit : les fichiers de l'hôte, et, comme
  `/api/exercises`, l'inscription de chaque cible que nomment les cycles (`covering_runs`, par
  `TagEnrollment` : ses tags, l'identité de la console, en cache dix minutes) — rien d'autre d'Azure.
- **Un fil et son run** : le statut d'Orodruin nomme les runs de chaque rang. Avant qu'il le fasse, la
  fenêtre de la demande dont l'expérience et la cible sont celles du fil est la sienne : une demande ne
  porte une paire qu'une fois.
- **Mesuré comme sur l'accueil** : le rapport du run arrivé, sa décision est celle que
  `indicators.decision_of` rattache, ses temps ceux de `run_report.timeline`, sa fin celle de BL1, par
  `indicators.incident_of` — une fonction que l'accueil appelle aussi désormais. Avant le rapport, les
  mêmes fonctions sur la fenêtre (T0 à son début, la détection au premier cycle de la technique du fil,
  sur sa cible, dans la fenêtre, par `covering_runs`), et la ligne dit qu'elle est provisoire. Une
  panne : les décisions d'isoler ou de bloquer sur sa cible pendant elle (`containment.fault_run`), sans
  celles que l'accueil rattache à une attaque (de la demande, ou de tout run de l'hôte depuis son
  début : `others`), comme sur l'accueil ; son retour vérifié, avec son temps. Les techniques passent
  avant les pannes, leur nature lue au catalogue, sinon à la fenêtre, sinon au rapport. Une mesure
  avant le rapport porte `≈` sur la pastille et dans la chronologie.
- **La fin d'une demande** :
  - Orodruin dit qu'il l'a finie ou refusée ;
  - ou une de ses fenêtres a été fermée par « Stop all » (`closed_by: orodruin-kill`) : l'arrêt
    d'urgence tue le lanceur sans rien publier, aucun autre fil ne part ;
  - ou aucune de ses fenêtres ne vit et Orodruin, après en avoir parlé (son statut, une fenêtre), se
    tait depuis plus de `SILENT_S` (35 min) — une demande écrite et jamais portée reste écrite ; un
    statut illisible compte depuis l'heure de la demande. Son
    lanceur publie le statut avant et après chaque fil ; entre deux, il ne se tait que pendant qu'il
    attend une VM isolée (`WAIT_ISOLATION_S`, 20 min), et un fil fini garde sa fenêtre vivante pendant
    la grâce (15 min). C'est ce qui finit une demande arrêtée par « Stop all » entre deux fils : aucune
    fenêtre n'y porte `orodruin-kill`, et le verdict d'Orodruin publié reste `armed` (sa VM est
    arrêtée, rien ne le republie).

  Une fenêtre ne compte comme vivante que dans ses bornes (`follow.alive`) : un début pas plus en
  avance que `FUTURE_SKEW_S`, une vie pas plus longue que `MAX_DURATION_S`, plus la grâce. Une fenêtre
  qui porte l'id de la demande, forgée ou sur une horloge décalée, ne garde jamais les fils
  verrouillés ; une fenêtre qui n'a pas pu commencer ne dit rien de la demande. Un statut présent mais
  illisible, ou d'une autre demande, n'est jamais « pas encore portée » (`status_unreadable`, A0).
- **La page** suit la vie d'un fil décidée le 30/10. « New plan » n'abandonne qu'une demande dont
  Orodruin n'a encore rien dit. En cours, ni ✕ ni nouveau fil. Finie, les fils se déverrouillent et
  gardent leur dernier résultat. « Run again » écrit une nouvelle demande des mêmes fils. Les cartes
  bleues disent ce que la demande en cours fait sur leur cible (jamais une demande finie : `/api/state`
  dit alors l'état de la VM).
- **Vérifié dans Chromium** sur le jeu d'exemple (les pièces de `scripts/console_shots.py`, un dossier
  jetable) : trois fils — une technique contenue, une panne, une technique ratée —, écrite, en cours,
  finie, rechargée ; un run au nom piégé (`<img onerror>`), dit « not believed by Glorfindel » ; aucune
  erreur JS, aucune violation de CSP, rien d'exécuté.
- **La relecture 5.5 (31/10)** a fait corriger : une fenêtre hors de ses bornes qui gardait la
  demande en cours ; un statut illisible lu « pas encore portée », et un statut d'une autre demande
  pris pour celui-ci ; la mesure provisoire dite sur T0 seulement ; la portée de `taken` et l'ordre
  sans catalogue pour une panne ; « Stop all » entre deux fils, qui laissait les fils verrouillés
  2 h 15. Mutants M2481–M2490. La seconde relecture : une demande écrite et jamais portée passait
  « finie » au bout de 35 min (M2496).
- **Mutants M2450–M2473**, tous attrapés (`tests/unit/test_console_dagorlad_follow.py`) : chaque fin de
  demande ignorée ou prise trop tôt ; un cycle d'une autre technique, d'une autre VM, hors de la fenêtre
  ou non attribué pris pour le fil ; le rapport arrivé et le run encore mesuré sur sa fenêtre ; une
  isolation qui n'a pas tenu dite contenue (ici et sur l'accueil) ; la fenêtre d'une autre demande ou
  d'un autre fil ; la décision d'une attaque comptée contre la panne suivante ; le retour d'une panne
  dit vérifié ; une carte jamais dite à juger ; la route qui prend un POST ; côté page, un fil retiré
  pendant la demande, « New plan » sur une demande lancée, une demande finie jamais déverrouillée, le ✕
  d'un fil verrouillé, une demande gardée prise quelle que soit sa forme, une carte bleue qui dit une
  demande finie.


### Construit : les drills (DG-d, #350, 03/11)

- **Le cœur** : `eregion_core/drill.py`, partagé (D1). Un drill a un nom (a-z, 0-9, `-`), un auteur
  (`operator`, `annatar`, `eregion`), une description et une heure facultatives, et de 1 à 20 fils :
  une expérience du catalogue et une cible. `read` est son seul lecteur, exact : un champ de plus, une
  valeur d'une autre sorte, et il refuse. Un drill livré est d'Eregion et vise par zone seulement ;
  celui de l'instance, par nom seulement. Jamais un identifiant de ressource, nulle part.
- **Les couches** : `drills/` (livrés : `bl1-reponse`, la panne puis T1136.001 sur le banc, comme la
  campagne déclarée de BL1 ; `sentinelle`, T1136.001 sur une VM inscrite de la zone production, la sentinelle vide par exemple), copiés dans l'image de la
  console ; `~/.eregion/console/drills/` (`EREGION_DRILLS_DIR`), le répertoire de la console, monté par
  elle seule. Un drill de l'instance du nom d'un drill livré le remplace ici, et la liste le dit ; un
  fichier illisible est listé avec la raison ; illisible dans l'instance, il n'est jamais remplacé en
  silence par le livré. Un fichier se lit borné, jamais à travers un lien, et porte le nom de son
  drill.
- **« Save as drill »** : `POST /api/dagorlad/drills`, derrière SEC1 (jeton, origine, corps JSON). Le
  navigateur envoie un nom, une description, et par fil l'expérience et la cible tirée. La console
  garde le nom de chaque VM, lu parmi les VM inscrites lues maintenant (une autre cible : rien n'est
  gardé), jamais son identifiant. L'écriture est entière (à côté, puis à sa place), en mode 600 dans
  un répertoire 700 ; par-dessus un drill du même nom seulement avec `replace`.
- **La liste et le chargement** : `GET /api/dagorlad/drills`, `GET /api/dagorlad/drills/<nom>`
  (le drill placé sur les VM lues maintenant), `GET /api/dagorlad/drills/<nom>/yaml` (l'export). Charger
  pose des fils, rien d'autre : un fil nommé sur sa VM ; un fil de sélecteur « à poser », avec les
  candidates de sa zone et, pour chacune, quand elle a joué cette technique ici pour la dernière fois
  (les rapports de run de l'hôte : un indice). La demande ne s'écrit pas tant qu'un fil attend ses VM.
- **La commande** : `make orodruin-exercise DRILL=<nom> [TARGETS=…]`. Sur le poste, le drill de
  l'instance (Imladris, ou le poste avec `REQUEST_FROM=local`), sinon le livré du dépôt ; ses fils posés sur
  les VM inscrites lues par Azure avec l'identité de l'opérateur ; un drill livré sans `TARGETS` est
  refusé, ses candidates listées ; chaque fil jugé par `exercise_plan` ; puis la demande, comme
  `REQUEST=`. `DRILL` et `TARGETS` viennent de la ligne de commande, jamais de l'environnement.
- **Vérifié dans Chromium** sur le jeu d'exemple (`scripts/console_shots.py`) : la ligne DRILLS sur le
  Board, puis `bl1-reponse` chargé, ses deux fils « à poser » (`docs/images/dagorlad/drills.png`) ; aucune
  erreur JS, aucune violation de CSP.
- **Mutants M3300–M3319**, tous attrapés : un drill livré qui nomme une VM, un drill de l'instance par
  sélecteur, un identifiant pris pour un nom, un champ de plus, un auteur faux ; **un fil de sélecteur
  posé tout seul sur la première VM de sa zone** ; une VM donnée prise pour une autre zone ; une VM
  donnée qu'aucun fil ne prend, tue ; un fil refusé envoyé ; un enregistrement par-dessus un autre ; le
  livré pris à la place d'un drill de l'instance illisible ; un fichier lu à travers un lien, ou qui
  porte un autre drill ; la commande qui fait la demande d'un autre drill ; la console qui garde les
  identifiants, ou une cible non inscrite ; un drill chargé posé sur toutes les VM de sa zone ; la page
  qui écrit la demande pendant qu'un fil attend ; `DRILL` lu de l'environnement ; `TARGETS` absent pris
  pour `all`.
- **La relecture 5.5 (03/11)** a fait corriger :
  - **deux VM du même nom** (un jumeau copié d'un banc garde ses noms) : un fil nommé prenait la
    première, en silence. Un nom que porte plus d'une VM inscrite ne prend plus aucune VM : il n'est
    jamais gardé par « Save as drill » (409), il se pose « à poser » avec ses VM dites par leur groupe,
    et la commande le refuse. L'indice de la dernière exécution se rattache à la VM par son
    identifiant, jamais à son homonyme ;
  - la commande lisait un drill de l'instance à travers un lien, ou prenait le livré à la place d'un
    lien cassé : un lien est refusé ;
  - la liste des VM des tests passait par une variable d'environnement : c'est `DRILL_VMS=`, sur la
    ligne de commande seulement, et la commande dit qu'elle ne lit pas Azure ;
  - le nom d'un drill livré n'est plus proposé à « Save as drill » ; une couche de plus de 200 drills dit
    combien ne sont pas listés ; `sentinelle` vise une VM inscrite de la zone production, la sentinelle
    par exemple.
  Mutants M3372–M3379.

### Construit : les drills d'Annatar (DG-e, #351, 04/11)

Les campagnes d'Annatar deviennent des drills dont Annatar est l'auteur (décision 3 du 30/10 ; la
voie de la ligne de commande, décision A de Jonathan du 04/11, sur une page de schémas).
- **Le cœur** : `eregion_core/proposal.py`. L'ordre de la kill-chain y a sa seule définition
  (Annatar la lit de là). `chain` : les techniques implémentées du catalogue qui disent ne rien
  détruire (une entrée qui ne le dit pas n'est jamais prise pour inoffensive), d'une VM, dans l'ordre
  de la kill-chain, cinq par défaut. `campaign_drill` : le drill d'une campagne, auteur `annatar`, nommé
  `annatar-<id de la campagne>`, passé par le lecteur unique des drills.
- **« Ask Annatar for a drill »** : `GET /api/dagorlad/propose?target=<rid>`, lecture seule. Une VM
  inscrite lue maintenant, choisie par l'opérateur (un bouton par VM) ; la section Annatar active
  (`sections.status` : ses traces dans `runs/`, ou `EREGION_CONSOLE_SECTIONS`), sinon rien — ce que
  disent aussi les cartes rouges du tableau. Le planificateur reste aveugle : il ne lit ni les règles ni les modes de Glorfindel, et la
  console n'appelle jamais le modèle (le planificateur par le modèle reste
  `annatar campaign plan --llm`, un geste de l'opérateur). Aucune technique destructive : l'opérateur
  la tire à la main et tape son nom à la commande, comme pour tout fil. La console n'importe pas le
  paquet d'Annatar (D1).
- **« Import YAML »** : `POST /api/dagorlad/drills/import` (`{"yaml"}`), un POST parce que le corps
  ne tient pas dans une adresse ; il n'écrit rien. Le drill est relu comme un drill de l'instance
  (jamais celui d'Eregion), puis posé sur les VM inscrites lues maintenant, comme « Load ». Un YAML
  imbriqué au-delà de la profondeur du lecteur est refusé (400), jamais une erreur 500 ; la frontière
  de la console refuse d'abord un corps de plus de 64 Ko (413).
- **« Save as drill »** garde l'auteur des fils du tableau : `annatar` quand Annatar les a proposés,
  corrigés ou non ; jamais `eregion`. Un tableau vidé, ou dont le dernier fil est retiré, redevient
  celui de l'opérateur. Après « Load » ou « Import », le nom et la description du drill lu sont
  proposés.
- **La ligne de commande** : `annatar campaign plan` écrit `annatar-<id>.yaml` à côté du manifeste,
  en mode 600. Sa chaîne : les scénarios synthétisés (une technique que le synthétiseur écarte n'y est
  pas) ; une campagne déclarée y garde aussi ses pannes, dans l'ordre de la déclaration. Un drill que
  le lecteur refuse, ou qui ne s'écrit pas, est dit (jamais un fichier à moitié écrit), et la campagne
  reste planifiée. `annatar campaign run` ne change pas.
- **La relecture 5.5 (04/11)** a fait corriger : un YAML imbriqué (`[` × 500) levait une erreur 500 à
  l'import et traversait `load_file` (DG-d) ; un drill non écrit faisait tomber `campaign plan` ;
  le drill d'une campagne déclarée gardait une technique écartée par le synthétiseur ; le dernier fil
  retiré laissait « proposed by Annatar ». La demande que `campaign run` écrivait à côté du manifeste,
  que rien ne lisait, est retirée du lot : elle reviendra avec son lecteur (l'option C).
- **Fini quand, sur le faux** (`test_console_dagorlad_annatar.py`) : `annatar campaign plan
  --declared` (BL1, sur gondolin) écrit son drill ; il est importé (rien d'écrit), relu, gardé
  (auteur annatar), puis lancé par `make orodruin-exercise DRILL=<nom>` contre un faux ssh et un faux
  scp. La demande portée à Orodruin a la chaîne de la campagne, dans son ordre.
- **Mutants M3560–M3579.**
