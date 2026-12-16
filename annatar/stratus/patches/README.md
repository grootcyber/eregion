# Les patchs relus du build de Stratus

`make stratus-build` (`scripts/stratus_build.py`) applique **chaque** fichier `*.patch` de ce
répertoire, par ordre de nom, à une **copie** de la source du submodule officiel
(`annatar/stratus/stratus-red-team`), puis construit le binaire. Le submodule reste l'officiel,
intact. Un patch qui ne s'applique pas refuse le build.

**Aucun patch aujourd'hui** (SPN1, #2005). Notre seul patch, `bastion-sku.patch` (le gabarit de VM
d'une technique : `Standard_D2as_v7` et une image Gen2), a été repris par l'amont
(DataDog/stratus-red-team#1044) et publié dans v2.39.0, le tag épinglé. Le build est donc le commit
officiel tel quel.

Le mécanisme reste, pour que la provenance « commit officiel + patchs relus » reste possible. Un
patch ajouté ici :
- ne change que ce que l'amont n'a pas encore pris (un gabarit de cible, jamais la logique d'une
  technique : pas de logique offensive maison) ;
- se propose à l'amont ;
- change le sha256 du binaire : relancer `make stratus-build` et l'enregistrer dans
  `annatar/stratus/PIN`, avec le nom du patch dans son en-tête.
