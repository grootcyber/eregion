# La réponse à une identité volée (IR1, #547) — conception

> **IR1a fait (#552, 05/11)** : le plan sur chaque carte `identity_change`, ses paramètres lus dans
> Graph en lecture seule, les commandes complètes, le bouton Verify (held, not held, unreadable),
> `IDENTITY_ACTIONS`, la liste `never_target` d'IDI1 lue — `docs/glorfindel.md`, « Identités », et
> `docs/design/console.md`.
>
> **IR1b fait (#572, 05/11)** : le contrat de l'exécuteur, lu à son démarrage
> (`glorfindel/providers/azure/identity_contract.py`, `glorfindel identity-contract`) — son jeton
> Graph, puis ses droits relus dans Graph en lecture seule, contre la liste fermée ; un droit en
> trop, `beyond_contract`, un contrat illisible, `contract_unreadable` : passif, il refuse de
> démarrer ; son application en Terraform d'Imladris (anciennement H0), désactivée par défaut
> (`infra/glorfindel-host/identity_executor.tf`), ses deux permissions consenties par Jonathan à
> l'apply — `docs/operations.md`, « L'exécuteur d'identité ». Aucun verbe n'est écrit. Le reste
> (IDI1b, IR1c à IR1e) est encore une conception.
>
> **IR1c décidé (IR1c0, #1458, 01/12 ; réponses de Jonathan et DOC16, #1489, 02/12)** : le premier
> verbe de la 1.0, sur le tenant de test, et ses lots, IR1ca à IR1ci — le §9. Le verbe : désactiver le
> principal d'une application inscrite, puis le réactiver ; un verbe lourd, signé par la clé de
> l'opérateur. L'exécuteur, `identity`, une application native du tenant de test, dans un conteneur à
> part sur Imladris ; la watch vérifie en lisant l'annuaire du tenant de test. Les huit réponses :
> §9.10 ; chez un client : §9.11. IR1cb (#1492) fige les noms du tenant de test et tranche ses deux
> réserves : §9.12. IR1ch (#1503) conçoit le geste de l'opérateur ; sa question, la Q9.9, est tranchée
> par Jonathan (la clé de l'opérateur chiffrée par une phrase de passe) : §9.13.
>
> **IDI1b écrit (#573, 05/11), rien appliqué** : l'hypothèse 13 est tranchée sur le fournisseur
> verrouillé — `azuread` 3.10.0 ne sait créer ni une unité restreinte, ni un ensemble d'attributs, ni
> l'attribut sur un utilisateur ; il sait l'appartenance et un rôle à la portée d'une unité. L'unité et
> l'ensemble se créent par l'API de Graph (`infra/terraform/scripts/entra_bench_unit.py`), le reste en
> Terraform (`infra/terraform/entra_bench_unit.tf`, désactivé) ; la garde en deux moitiés est
> `user_enrollment` (`eregion_core/inscription.py`). Les gestes : `docs/operations.md`, « Les
> utilisateurs de test du banc (IDI1b) ».
>
> **Statut : conception, 05/11.** C2 détecte un vol d'identité dans Entra ID, mais n'y
> répond pas : l'escalade donne des commandes à taper. Ce document prépare la réponse : retirer,
> révoquer, désactiver, toujours sur l'approbation d'un humain. Jonathan a tranché les six
> questions du §7 le 05/11 (la section finale, « Les décisions de Jonathan ») ; le document est
> écrit selon ces décisions.
>
> **Règle de lecture.** Ce qui est lu dans le code est une affirmation, avec son fichier et sa
> ligne (au commit `67d1c24d`). Ce qui est dit d'Entra ID et de Microsoft Graph vient de la
> documentation officielle de Microsoft (les sources, §8) : c'est une **hypothèse**, à mesurer sur
> le tenant du banc (§5). Rien n'est mesuré ici : ni ID1 (les journaux d'Entra dans le workspace),
> ni IDI1 (une identité inscrite au banc) ne sont faits.
>
> Ce document suit la file d'actions signée de FS1 (`docs/design/file-actions-signee.md`, #413,
> conception et décisions de Jonathan du 04/11) et en reprend le modèle de l'exécuteur de restore
> (FS1g).

## 0. En bref

- **Aujourd'hui**, C2 détecte quatre constats sur Entra ID : un identifiant ajouté, un
  consentement, un rôle privilégié, une connexion inhabituelle d'un principal de service. La
  décision est construite par le code, sans modèle : une carte `identity_change`, ancrée, sans
  bouton, avec des commandes pour un humain. Aucune action n'existe, même sur approbation.
- **Cinq actions** répondent à ces constats, de la plus légère à la plus lourde : retirer
  l'identifiant ajouté, révoquer les sessions, retirer l'attribution de rôle, retirer ou bloquer
  le consentement, désactiver le principal ou l'utilisateur. Aucune n'est instantanée : un jeton
  déjà émis vit jusqu'à son expiration, 60 à 90 minutes par défaut (doc).
- **Jamais autonome, toutes, quel que soit le mode.** Le faux positif sur une identité est le plus
  cher qui soit, la détection arrive tard (jusqu'à 30 minutes), et aucune précision n'est mesurée.
- **Par la file signée de FS1**, mais **jamais exécutée par la watch** : par un **exécuteur
  d'identité** à part, comme l'exécuteur de restore de FS1g. Il ne relève que des demandes
  signées, rattachées à une proposition que la watch a signée, et il relit lui-même la preuve
  dans les journaux avant d'agir.
- **Le moindre privilège tranche le partage.** Retirer un identifiant et désactiver un principal
  de service tiennent dans `Application.ReadWrite.OwnedBy` : l'exécuteur n'agit que sur les
  applications dont il est propriétaire, c'est-à-dire celles qu'IDI1 inscrit. Désactiver un
  **utilisateur de test** passe par un User Administrator borné à **l'unité administrative du
  banc** (§3.6). Révoquer les sessions est permis, borné par le code aux utilisateurs inscrits.
  Retirer un rôle ou un consentement exige un droit qui permet, selon Microsoft, de « s'accorder
  des privilèges à soi-même » : **aucune identité d'Eregion ne le tient**. Ces deux actions
  restent un plan, que l'humain exécute avec son propre compte, et qu'Eregion vérifie ensuite ;
  en zone `production`, le retrait d'un secret aussi.
- **L'approbation suit le poids** : un clic dans la console pour un verbe léger et réversible ;
  le poste de l'opérateur, le nom de la cible tapé, pour un verbe lourd (retirer un secret,
  désactiver un principal ou un utilisateur). **Le bot montre, il n'agit pas.**
- **Glorfindel ne vise jamais ses propres identités, celle d'Orodruin, ni celle d'un opérateur** :
  une liste `never_target`, refusée deux fois par le code (la proposition, l'exécution), et une
  troisième fois par Entra ID, puisque l'exécuteur n'est propriétaire d'aucune d'elles.
- **D'abord le plan et sa vérification, en lecture seule** (IR1a), sans attendre FS1 ni IDI1.
  L'écriture (IR1c) attend la file (FS1a, FS1b), l'exécuteur (FS1g) et l'inscription (IDI1, et
  IDI1b pour les utilisateurs de test).

---

## 1. Ce que C2 fait aujourd'hui, lu dans le code

### 1.1 Les quatre constats

Les règles sont dans `glorfindel/rules/azure/detection_rules.yaml:390-562`, source `azure_entra`,
lues dans le même workspace que Perf, Syslog et AzureActivity. Les journaux d'Entra n'y arrivent
qu'avec un paramètre de diagnostic **du tenant** (`infra/terraform/entra_logs.tf`, proposé,
désactivé) : c'est ID1.

| Règle | TTP | Table | Seuil (en code, `glorfindel/providers/azure/entra.py:113-125`) |
|---|---|---|---|
| `entra-credential-added` | T1098.001 | `AuditLogs` | chaque ajout réussi d'un secret, d'un certificat ou d'un identifiant fédéré, sur une application ou un principal de service ; un retrait n'est pas un constat |
| `entra-app-consent` | T1528 | `AuditLogs` | chaque consentement réussi, délégué ou d'application, une carte par opération |
| `entra-privileged-role-assigned` | T1098.003 | `AuditLogs` | un rôle d'annuaire de `PRIVILEGED_ROLES` (`entra.py:62`), permanent, éligible ou à portée d'une unité administrative ; un rôle sans nom lu est gardé |
| `entra-sp-unusual-signin` | T1078.004 | `AADServicePrincipalSignInLogs` | une connexion réussie d'un principal de service depuis une adresse jamais vue en 14 jours, s'il a au moins `MIN_BASELINE_DAYS` jours d'historique |

L'adaptateur marque l'identité de Glorfindel, acteur (`GlorfindelIdentity`) ou cible
(`GlorfindelManaged`), sans jamais rien écarter sous elle (`entra.py:127-135`). Les deux marques
rendent la carte critique.

### 1.2 La décision : le code, sans modèle, sans action

- **`decide`** renvoie à `_identity_decision` dès qu'un signal est une identité
  (`glorfindel/agent.py:1576-1577`). Cette fonction (`agent.py:1058`) ne fait ni enquête ni appel
  au modèle : aucun UPN ne part au fournisseur. Elle pose `action: ""`, `escalate: True`,
  `held_by: "identity"`, et ses étapes viennent de `entra.describe`.
- **L'escalade** prend toujours le type `identity_change` (`agent.py:761`, `agent.py:1940-1941`),
  quoi qu'il soit arrivé jusque-là.
- **Deux verrous, mesurés chacun** : `decide` construit la décision, et la route après `decide`
  n'envoie jamais une identité vers une action
  (`tests/unit/test_entra_detection.py::test_the_route_after_decide_never_sends_an_identity_detection_to_an_action`,
  `::test_past_a_decide_that_would_act_nothing_runs`).
- **Ni mémoire ni incident** (`agent.py:276-277`), et la source est toujours `real` : une fenêtre
  d'exercice ne dit rien d'une identité, tant qu'aucune ne s'inscrit (`agent.py:2146`).
- **La carte est ancrée** : jamais approuvable en un clic, ni bouton ni commande à exécuter
  (`_ANCHORED_TYPES`, `eregion_console/api.py:1628`, `glorfindel/bot.py:65`,
  `eregion_console/static/glorfindel.js:81-82` ;
  `test_no_button_nor_command_on_an_identity_card`).

### 1.3 Ce que l'escalade dit de faire à la main

`entra.describe` (`entra.py:160`) écrit le constat et des étapes. Ce sont des commandes pour un
humain, jamais exécutées.

| Constat | Les étapes |
|---|---|
| identifiant ajouté (`:168`) | vérifier avec l'auteur ou le propriétaire ; lister les identifiants (`az ad app credential list`, `az ad sp credential list`) ; non voulu : `az ad app credential delete --id <id> --key-id <keyId>`, puis revoir les connexions du principal depuis l'ajout |
| consentement (`:182`) | vérifier l'application et ses permissions ; révoquer l'octroi (`DELETE oauth2PermissionGrants/<id>`, ou `DELETE servicePrincipals/<id>/appRoleAssignedTo/<id>`) ; bloquer la connexion de l'application cliente (`az ad sp update --set accountEnabled=false`), **jamais** celle du principal de la ressource, qui couperait tout le tenant (`test_a_consent_card_never_proposes_to_block_the_resources_principal`) ; révoquer les sessions de qui a consenti |
| rôle privilégié (`:213`) | vérifier l'attribution ; la retirer (`DELETE roleManagement/directory/roleAssignments/<id>`) ; revoir ce que le nouveau membre a fait, révoquer les sessions de l'auteur |
| connexion inhabituelle (`:225`) | vérifier l'adresse avec le propriétaire ; non attendue : retirer ses identifiants et bloquer sa connexion, « l'usage légitime s'arrête aussi : au propriétaire d'en décider » |
| l'identité de Glorfindel, acteur ou cible (`:245-252`) | renouveler ses identifiants, vérifier ses identifiants et ses rôles |

Toute carte finit par : « Glorfindel n'agit jamais seul sur une identité (détection seule) ».

### 1.4 Ce qui manque

1. **Aucune action**, même approuvée par un humain : il ouvre le portail ou un terminal, sous son
   propre compte.
2. **Des identifiants à trouver** : `<keyId>`, l'id de l'octroi, l'id de l'attribution. La carte
   ne les lit pas dans Graph ; la ligne du journal en donne une partie (`CredentialAdded`).
3. **Aucune vérification après le geste** : la carte ne sait pas si l'identifiant a été retiré,
   ni si le principal est encore actif.
4. **Aucune trace du retour arrière** : ce qui a été retiré n'est noté nulle part, et le
   remettre dépend de la mémoire de l'humain.

---

## 2. Les actions possibles

Elles vont de la plus légère à la plus lourde. Pour chacune : l'API Microsoft Graph, le droit
minimum, la réversibilité, la vérification après l'action, le retour arrière, et l'effet de bord
sur une charge réelle. Ce qui est cité vient de la documentation (§8) ; le reste est marqué
**hypothèse**.

**Ce qui vaut pour toutes** :
- **Un jeton déjà émis vit jusqu'à son expiration.** Sa durée par défaut est tirée entre 60 et
  90 minutes, 75 en moyenne (doc, « Configurable token lifetimes »). Quand le client et la
  ressource prennent en charge l'évaluation continue de l'accès (CAE), elle peut monter à 24 ou
  28 heures, mais ces jetons sont alors « revoked in near real time in response to critical events
  such as account disablement and password changes » (doc). Supprimer un octroi délégué le dit
  aussi : « Existing access tokens will continue to be valid for their lifetime » (doc).
  **Hypothèse** : il en va de même d'un jeton d'application après le retrait de son identifiant.
- **Une écriture ne s'applique pas tout de suite** : « there might be a small delay of a few
  minutes before tokens are revoked » (doc, `revokeSignInSessions`).
- **Une application et son principal de service sont deux objets** : un identifiant s'ajoute à
  l'un ou à l'autre, et C2 dit lequel (`TargetType`). Leurs `id` diffèrent, et leur `appId` est
  commun.
- **Une identité managée est hors champ** : C2 ne lit pas sa table de connexions
  (`detection_rules.yaml:534`), et son principal suit la ressource Azure qui le porte
  (**hypothèse** : Graph ne lui ajoute ni ne lui retire d'identifiant).

### 2.1 Retirer l'identifiant ajouté

- **L'API** :
  - un secret : `POST /applications/{id}/removePassword` ou `POST /servicePrincipals/{id}/removePassword`,
    avec `{"keyId": …}` ; réponse `204` (doc) ;
  - un certificat : `POST /applications/{id}/removeKey` exige une preuve de possession, un JWT
    « signed with a private key that corresponds to one of the existing valid certificates
    associated with the application » (doc). Eregion ne tient pas cette clé : il passe donc par
    `PATCH /applications/{id}` (ou `/servicePrincipals/{id}`) avec la collection `keyCredentials`
    moins ce `keyId` (doc, « Update servicePrincipal » : `keyCredentials` modifiable).
    **Hypothèse** : le `PATCH` remplace la collection entière, sans condition de version ; deux
    écritures concurrentes s'écrasent. Il faut relire juste avant et juste après ;
  - un identifiant fédéré : `DELETE /applications/{id}/federatedIdentityCredentials/{id}` ; réponse
    `204` (doc).
- **Le droit minimum** : en application, `Application.ReadWrite.OwnedBy`, pour les trois (doc). Sa
  description : « It cannot update any apps that it is not an owner of » (doc, « permissions
  reference »). En délégué, `Application.ReadWrite.All` avec le rôle Cloud Application
  Administrator ou Application Administrator, ou bien le propriétaire de l'application (doc).
- **La réversibilité** :
  - **un secret : irréversible.** Sa valeur n'est rendue qu'à sa création (**hypothèse de
    lecture** de `addPassword`) ; une fois retiré, il ne revient pas ;
  - **un certificat : réversible**, si sa partie publique a été lue avant. La propriété `key` « Requires
    `$select` to retrieve; only available for single object requests » (doc, `keyCredential`) :
    `GET /applications/{id}?$select=keyCredentials`, gardé par l'exécuteur avant le retrait ;
  - **un identifiant fédéré : réversible**, sa définition (nom, émetteur, sujet, audiences) se
    recrée à l'identique.
- **La vérification** :
  - `GET /applications/{id}?$select=passwordCredentials,keyCredentials` (ou le principal) ne
    montre plus ce `keyId`, et la liste des identifiants fédérés ne montre plus le sien ;
  - plus tard, la ligne de `AuditLogs` de ce retrait, sous l'identité de l'exécuteur ;
  - **hypothèse** : passé l'expiration des jetons, plus aucune connexion du principal avec cet
    identifiant (`AADServicePrincipalSignInLogs` nommerait l'identifiant utilisé ; colonne à
    mesurer).
- **Le retour arrière** : un certificat se remet par le même `PATCH`, la collection plus la partie
  publique gardée ; un identifiant fédéré par `POST /applications/{id}/federatedIdentityCredentials`.
  Un secret ne se remet pas : le propriétaire en crée un autre et le distribue. C'est un geste
  humain.
- **L'effet de bord** : si l'identifiant retiré est bien celui de l'attaquant, les identifiants
  légitimes restent, et l'application de production ne voit rien. Si c'est un faux positif (la
  rotation d'un pipeline, le cas d'exclusion connu de C2), l'application perd l'identifiant
  qu'elle vient de recevoir : elle échoue à son prochain jeton, dans l'heure et demie (hypothèse).

### 2.2 Révoquer les sessions

- **L'API** : `POST /users/{id}/revokeSignInSessions`. Elle « Invalidates all the refresh tokens
  issued to applications for a user (and session cookies in a user's browser), by resetting the
  signInSessionsValidFromDateTime user property to the current date-time » (doc). Elle ne vaut pas
  pour un utilisateur externe, qui se connecte par son propre tenant (doc).
- **Un principal de service n'a pas de session à révoquer** : le flux des identifiants du client
  ne délivre pas de jeton d'actualisation (**hypothèse**, doc du flux « client credentials »).
  Pour lui, l'équivalent est 2.1, puis 2.5.
- **Le droit minimum** : `User.RevokeSessions.All`, en délégué comme en application (doc). En
  délégué, le rôle dépend du rôle de la cible : le tableau « Who can reset passwords » liste les
  rôles qui peuvent « reset passwords and invalidate refresh tokens », du Helpdesk Administrator
  pour un utilisateur sans rôle au Privileged Authentication Administrator pour tout
  administrateur (doc). **Hypothèse** : en application, la permission seule suffit, pour tout
  utilisateur du tenant, administrateurs compris, et ne se borne pas à une unité administrative. À
  mesurer : c'est la portée que la décision du Q3 demande de mesurer au banc. Et dans une unité
  administrative **restreinte**, une permission d'application ne s'applique pas à ses membres
  (§3.6) : la révocation d'un utilisateur de test y passerait par le rôle borné à l'unité.
- **La réversibilité** : irréversible dans l'acte, il n'y a rien à remettre ; mais l'effet ne
  coûte qu'une nouvelle connexion. C'est l'action la moins lourde dans son effet.
- **La vérification** : `GET /users/{id}?$select=signInSessionsValidFromDateTime` donne une heure
  postérieure à la demande ; ensuite, une actualisation refusée dans `SigninLogs` (**hypothèse** :
  le code d'erreur, à mesurer). Un jeton d'accès déjà émis reste valable jusqu'à son expiration.
- **Le retour arrière** : aucun, et aucun n'est nécessaire : l'utilisateur se reconnecte.
- **L'effet de bord** : l'utilisateur se reconnecte partout, avec son MFA. Un compte d'utilisateur
  qui sert de compte de service (un flux hérité) s'arrête jusqu'à ce que quelqu'un se reconnecte
  (hypothèse). Elle n'arrête pas un attaquant qui tient le mot de passe : il se reconnecte. La
  réinitialisation du mot de passe reste un geste humain, hors de ce lot.

### 2.3 Retirer l'attribution de rôle

- **L'API** :
  - une attribution active : `DELETE /roleManagement/directory/roleAssignments/{id}`, réponse `204` (doc) ;
  - une attribution éligible (PIM) : `POST /roleManagement/directory/roleEligibilityScheduleRequests`
    avec `"action": "adminRemove"`, `roleDefinitionId`, `directoryScopeId` et `principalId` (doc) ;
  - une attribution active par PIM : `roleAssignmentScheduleRequests`, même forme (**hypothèse** :
    page non lue ici).
- **Le droit minimum** : `RoleManagement.ReadWrite.Directory` pour la suppression ;
  `RoleEligibilitySchedule.ReadWrite.Directory` pour l'éligible ; et en délégué, « Privileged Role
  Administrator is the least privileged role supported for this operation » (doc, les deux pages).
  **La mise en garde de Microsoft** : « Permissions that allow granting authorization, such as
  RoleManagement.ReadWrite.Directory, allow an application to grant additional privileges to
  itself, other applications, or any user » (doc, « permissions reference »).
- **La réversibilité** : réversible. L'attribution se recrée avec le même triplet
  (`roleDefinitionId`, `principalId`, `directoryScopeId`) et, pour l'éligible, son échéance ; elle
  prend un nouvel `id`.
- **La vérification** : `GET /roleManagement/directory/roleAssignments?$filter=principalId eq '<p>'
  and roleDefinitionId eq '<r>'` est vide, de même pour les éligibilités ; puis la ligne
  « Remove member from role » de `AuditLogs` (hypothèse sur le nom).
- **Le retour arrière** : la même attribution recréée, avec le même droit.
- **L'effet de bord** : un administrateur légitime ou un pipeline (un principal de Terraform qui
  tient Application Administrator) perd le rôle ; ses écritures suivantes échouent en 403.
- **À côté** : l'attribution d'un rôle Azure (RBAC, que la règle d'AL1 lit dans `AzureActivity`)
  n'est pas un rôle d'annuaire. Elle se retire par l'API d'ARM, avec un droit d'Owner ou de User
  Access Administrator, qui porte la même mise en garde. Même traitement : hors d'IR1.

### 2.4 Retirer ou bloquer le consentement

- **L'API** :
  - un octroi délégué : `DELETE /oauth2PermissionGrants/{id}`, réponse `204` (doc). Deux octrois
    peuvent coexister pour une même application, l'un de l'utilisateur (`Principal`), l'autre de
    l'administrateur (`AllPrincipals`) (doc) : on les lit tous par `clientId` ;
  - une permission d'application (un rôle d'application) :
    `DELETE /servicePrincipals/{resource-id}/appRoleAssignedTo/{id}`, la méthode que la doc
    recommande ;
  - bloquer sans retirer : désactiver le principal de l'application cliente (2.5), ou
    `PATCH /servicePrincipals/{client-id}` avec `appRoleAssignmentRequired: true`, qui exige une
    attribution avant de délivrer un jeton à un utilisateur (doc). **Hypothèse** : cela n'arrête
    pas les jetons d'application.
- **Le droit minimum** :
  - octroi délégué : `DelegatedPermissionGrant.ReadWrite.All` (doc), qui « Allows the app to
    manage permission grants for delegated permissions exposed by any API (including Microsoft
    Graph) » (doc) ;
  - rôle d'application : `AppRoleAssignment.ReadWrite.All` (doc), avec cette mise en garde :
    « Permissions that allow granting authorization, such as AppRoleAssignment.ReadWrite.All, allow
    an application to grant additional privileges to itself, other applications, or any user »
    (doc). En délégué, Privileged Role Administrator est le moindre rôle pour les rôles
    d'application de Microsoft Graph (doc).
- **La réversibilité** : réversible, si l'octroi a été lu avant : `clientId`, `consentType`,
  `principalId`, `resourceId`, `scope` ; ou l'attribution : `principalId`, `resourceId`, `appRoleId`.
- **La vérification** : `GET /oauth2PermissionGrants?$filter=clientId eq '<sp>'` ne montre plus les
  portées retirées ; `GET /servicePrincipals/{client-id}/appRoleAssignments` ne montre plus le rôle.
- **Le retour arrière** : l'octroi ou l'attribution recréés à l'identique, avec le même droit.
- **L'effet de bord** : une intégration légitime perd l'accès au courrier, aux fichiers, à Graph,
  et s'arrête. Le principal de la **ressource** (Microsoft Graph lui-même) n'est jamais une
  cible : C2 le dit déjà (`entra.py:196-210`).

### 2.5 Désactiver le principal ou l'utilisateur

- **L'API** :
  - un principal de service : `PATCH /servicePrincipals/{id}` avec `{"accountEnabled": false}`
    (doc). La doc prévient : un principal hérite de propriétés de son application, et « updating a
    service principal may prompt the directory to refresh properties from the app registration,
    causing updates that weren't part of the original request » ;
  - un utilisateur : `PATCH /users/{id}` avec `{"accountEnabled": false}` (doc).
- **Le droit minimum** :
  - principal : `Application.ReadWrite.OwnedBy` en application (doc) ; en délégué, Application
    Administrator ou Cloud Application Administrator (doc) ;
  - utilisateur : « User.EnableDisableAccount.All + User.Read.All is the least privileged
    combination of permissions » (doc). C'est une **action sensible** : en application, il faut en
    plus un rôle d'administrateur, selon le rôle de la cible (doc, « Who can perform sensitive
    actions ») : Authentication Administrator ou User Administrator pour un utilisateur sans rôle,
    Privileged Authentication Administrator pour tout administrateur. **Décidé (Q2)** : un User
    Administrator attribué à la portée de l'unité administrative du banc, qui ne contient que ses
    utilisateurs de test (§3.6). La doc dit qu'à cette portée, « role permissions apply only when
    managing members of the administrative unit itself ».
- **La réversibilité** : réversible, `accountEnabled: true`, à condition de savoir qu'il était actif
  avant.
- **La vérification** : `GET …?$select=accountEnabled` vaut `false` ; puis des connexions refusées
  dans les journaux (**hypothèse** : le code d'erreur d'une application désactivée, à mesurer). Un
  client CAE perd ses jetons presque aussitôt ; les autres les gardent jusqu'à leur expiration
  (doc).
- **Le retour arrière** : `accountEnabled: true`, seulement si l'exécuteur l'a désactivé lui-même et
  l'a vu actif juste avant. Il ne réactive jamais ce qui l'était déjà avant lui.
- **L'effet de bord** : le plus lourd. L'application s'arrête entièrement, pour tous ses
  utilisateurs et toutes ses charges, et la production tombe. Un utilisateur est fermé dehors ; si
  c'est un administrateur, c'est peut-être celui qui doit répondre.

### 2.6 En une table

| Action | API | Droit minimum (application) | Réversible | Effet de bord si faux positif |
|---|---|---|---|---|
| retirer un secret | `removePassword` | `Application.ReadWrite.OwnedBy` | **non** | l'application perd l'identifiant qu'elle utilise |
| retirer un certificat | `PATCH keyCredentials` | `Application.ReadWrite.OwnedBy` | oui (partie publique gardée) | idem |
| retirer un identifiant fédéré | `DELETE federatedIdentityCredentials` | `Application.ReadWrite.OwnedBy` | oui | un pipeline fédéré (CI) s'arrête |
| révoquer les sessions | `revokeSignInSessions` | `User.RevokeSessions.All` (portée : hypothèse) | rien à remettre | une reconnexion |
| retirer un rôle d'annuaire | `DELETE roleAssignments`, `adminRemove` | `RoleManagement.ReadWrite.Directory` (**s'accorde des privilèges**) | oui | un administrateur ou un pipeline en 403 |
| retirer un consentement | `DELETE oauth2PermissionGrants`, `appRoleAssignedTo` | `DelegatedPermissionGrant.ReadWrite.All`, `AppRoleAssignment.ReadWrite.All` (**s'accorde des privilèges**) | oui (lu avant) | une intégration s'arrête |
| désactiver un principal | `PATCH accountEnabled` | `Application.ReadWrite.OwnedBy` | oui | l'application tombe |
| désactiver un utilisateur | `PATCH accountEnabled` | un rôle d'administrateur (retenu : User Administrator borné à l'unité du banc, §3.6), avec `User.EnableDisableAccount.All` + `User.Read.All` hors d'une unité restreinte | oui | un humain fermé dehors |

---

## 3. La place de chaque action dans Eregion

### 3.1 Jamais autonome : toutes, quel que soit le mode

C'est vrai pour les cinq, et en `full_auto` comme en `human_only`. Les raisons :

1. **Le faux positif le plus cher.** Une identité n'est pas bornée à une VM : un principal
   désactivé arrête une application partout, un administrateur fermé dehors ne répond plus. C2
   l'écrit déjà : « an autonomous action on an identity is the costliest false positive there is »
   (`agent.py:1063-1065`).
2. **Le faux positif connu est fréquent.** La rotation d'un identifiant par un pipeline ressemble
   trait pour trait à l'ajout d'un attaquant ; seul le propriétaire sait.
3. **L'autonomie n'achète pas de vitesse ici.** Les journaux d'Entra arrivent en minutes, parfois
   bien plus (`expected_latency_s: 1800`) ; un jeton volé vit 60 à 90 minutes, et l'attaquant a
   déjà agi. Le gain d'une réponse sans humain se compte en minutes, sur une fenêtre de plus d'une
   heure.
4. **Rien n'est mesuré.** Ni la précision des quatre règles, ni leur latence (ID1). Les critères de
   maturité qui ouvrent l'autonomie (ROADMAP) ne sont pas remplis, même pour une VM.
5. **Révoquer les sessions est le seul candidat sérieux**, parce que son effet est léger. Il reste
   humain : un attaquant qui provoque des événements (il peut enregistrer une application,
   choisir son nom) ferait déconnecter l'opérateur, encore et encore, au pire moment. Ce serait
   un déni de service contre le défenseur. À rouvrir après une observation mesurée, pas avant.

**Ce que cela donne dans le code, proposé pour IR1a et IR1c** :
- Un ensemble `IDENTITY_ACTIONS` (les verbes du §3.3), **disjoint** d'`AUTONOMOUS_ACTIONS` et
  inclus dans `HUMAN_APPROVAL_REQUIRED` (`glorfindel/response/policy.py:10`, `:20`), avec un test
  et un mutant par propriété.
- `_identity_decision` garde `action: ""`. Les deux verrous de C2 ne bougent pas. Aucun mode ne
  débloque un verbe d'identité : `_apply_autonomy_mode` ne le voit jamais, puisqu'aucune décision
  ne le porte.
- La carte reste `identity_change`, ancrée. L'approbation ne passe pas par son champ `action` :
  elle passe par des propositions distinctes, une par verbe (§3.2).

### 3.2 Ce que l'humain approuve : un plan, verbe par verbe

1. **La watch écrit un plan sur la carte**, par le code, depuis la ligne du journal et jamais par
   le modèle. Le plan dit les verbes dans l'ordre, chacun avec ses paramètres exacts : l'`id` de
   l'objet, le `keyId`, l'`id` de l'octroi ou de l'attribution. Avec IR1a, ces paramètres sont lus
   dans Graph, en lecture seule (§3.4).
2. **Chaque verbe que l'exécuteur peut faire porte une proposition**, signée par la watch sous
   `eregion.action-queue/1` (FS1 §2.4), avec `kind: "proposal"` et `plane: "identity"`. Elle porte
   en plus le tenant, l'objet visé et son type, les paramètres, et la preuve : le `CorrelationId`
   et l'`EventId` du constat.
3. **Les verbes que l'exécuteur ne peut pas faire** (le rôle, le consentement, le secret en zone
   `production`, une cible de `never_target`) restent des étapes : la commande exacte, à taper par
   l'humain avec son propre compte, puis un bouton **Vérifier** qui relit Graph et dit « tenu » ou
   « pas tenu ».
4. **L'humain approuve un verbe à la fois, selon son poids** (décision du Q4) :
   - **léger et réversible, un clic dans la console** : retirer un certificat ou un identifiant
     fédéré, les remettre, réactiver un principal ou un utilisateur, révoquer des sessions ;
   - **lourd ou irréversible, sur le poste de l'opérateur, le nom de la cible tapé** : retirer un
     secret, désactiver un principal, **désactiver un utilisateur**. C'est le geste d'un fil
     destructif de Dagorlad (DG-b) : la console ne fait que poser la demande ; une commande du
     poste (`make identity-act`, nom à fixer) la montre, demande le nom de la cible, le compare
     au nom que l'exécuteur relit dans Graph, puis la signe avec une clé de l'opérateur, épinglée
     chez l'exécuteur. Une console compromise ne peut donc pas taper ce nom à la place de
     l'humain. La forme exacte de cette clé (une troisième clé de FS1, à côté de celles de la
     console et du bot) se fixe dans IR1c.
5. **Le bot montre, il n'agit pas** (décision du Q5) : il dit le plan et donne le lien vers la
   console. Aucun verbe d'identité ne lui est permis ; une demande d'identité dans son répertoire
   est refusée, `verb_not_allowed`, carte critique.

Le plan, par constat :

| Constat | Verbes de l'exécuteur | Étapes pour l'humain |
|---|---|---|
| identifiant ajouté | `entra_remove_credential` (l'identifiant ajouté seul) | la rotation des autres identifiants, si l'auteur n'est pas attendu |
| consentement | `entra_disable_principal` (l'application **cliente**, jamais la ressource) | retirer l'octroi ou l'attribution ; révoquer les sessions de qui a consenti |
| rôle privilégié | `entra_revoke_sessions` (le membre ajouté, l'auteur s'il n'est pas attendu) ; `entra_disable_user` si l'auteur est un utilisateur de test inscrit | retirer l'attribution |
| connexion inhabituelle | `entra_remove_credential` (l'identifiant que la connexion a utilisé, s'il est lu et seul : CRD1, l'hypothèse 7 mesurée), sinon `entra_disable_principal` | la rotation des autres identifiants |
| l'identité de Glorfindel, acteur ou cible | aucun | renouveler ses identifiants (§3.5) |

Pour le consentement, s'ajoutent `entra_revoke_sessions` et, le cas échéant, `entra_disable_user`
sur l'utilisateur de test qui a consenti. Un verbe sur un utilisateur n'est jamais proposé pour un
utilisateur qui n'est pas inscrit (§3.6) : il reste une étape.

Et les verbes de retour : `entra_restore_credential` (certificat ou identifiant fédéré, depuis ce
que l'exécuteur a gardé), `entra_enable_principal` et `entra_enable_user` (seulement s'il l'a
désactivé lui-même).

### 3.3 Par la file signée de FS1, exécutée par un exécuteur d'identité

**Oui, la file de FS1.** Même format de demande (FS1 §2.3), mêmes clés par service (Q1 de FS1),
même vérification avant tout appel au cloud (FS1 §2.8). Les verbes d'identité s'y ajoutent, en
liste fermée : `entra_remove_credential`, `entra_restore_credential`, `entra_disable_principal`,
`entra_enable_principal`, `entra_revoke_sessions`, `entra_disable_user` et `entra_enable_user`
(décision du Q2). Ils ne sont permis qu'à la console, et chacun selon son poids : un verbe lourd
n'est accepté que signé par la clé de l'opérateur (§3.2).

**Mais jamais la watch.** Elle agit seule dans le graphe, et elle lit du texte que l'attaquant
écrit. SEC7 a fixé la même règle pour le restore : « même un bogue ou une décision détournée ne le
pourrait pas ». Un droit d'écriture sur Entra ID dans la watch serait à portée de toute
décision autonome mal routée. FS1g a tranché le restore par **un exécuteur à part** (décision du
04/11) ; Jonathan a retenu le même modèle pour l'identité (décision du Q1, 05/11).

**L'exécuteur d'identité** est un service qui :
- n'a **aucun chemin autonome** : il ne fait que relever des demandes signées ;
- relève son propre répertoire de demandes, distinct de celui de la watch, pour que la watch ne
  lise jamais un verbe d'identité et que lui ne lise jamais un verbe de VM. La forme exacte suit
  celle que FS1g fixera pour le restore ;
- vérifie la demande comme la watch (FS1 §2.8 : forme, signature, clé épinglée du service,
  fraîcheur, nonce, verbe permis à ce service) ;
- vérifie la proposition avec **la clé publique de la watch, épinglée chez lui**
  (`EREGION_WATCH_KEY`, comme un injecteur, SEC19), jamais lue sur le disque partagé ;
- puis rejoue ses propres gardes, avant tout appel d'écriture :
  1. le tenant de la proposition est le sien ;
  2. la cible est **inscrite** (IDI1 pour une application ou un principal, IDI1b pour un
     utilisateur de test, §3.6 ; lue maintenant dans Graph) et dans une zone qui permet ce
     verbe : en `production`, jamais un verbe irréversible (le retrait d'un secret) ;
  3. la cible n'est pas dans `never_target` (§3.5) : jamais un opérateur ni un compte de secours ;
  4. un verbe sur un utilisateur respecte son débit (décision du Q3) : au plus quelques
     révocations et une désactivation par heure et par utilisateur, et un plafond pour tout le
     banc (les chiffres se fixent dans IR1c) ; au-delà, `rate_limited`, carte ;
  5. un verbe lourd est signé par la clé de l'opérateur, et le nom tapé est celui que
     l'exécuteur relit dans Graph (§3.2) ; sinon `operator_gesture_missing` ;
  6. **la preuve tient** : il relit lui-même la ligne de `AuditLogs` (ou de
     `AADServicePrincipalSignInLogs`) par son `CorrelationId`, avec son propre rôle de lecture du
     workspace, et elle dit ce que dit la proposition. Une watch compromise ne lui fait donc pas
     croire à un constat qui n'existe pas ;
  7. **l'état tient** : le `keyId` est encore sur l'objet, le principal ou l'utilisateur est encore
     actif. Sinon : `nothing_to_do`, et c'est dit ;
- garde ce qu'il faut pour le retour (la partie publique d'un certificat, la définition d'un
  identifiant fédéré, l'état `accountEnabled` d'avant) dans un répertoire que lui seul monte ;
- agit, vérifie (§2), et écrit un reçu signé par **sa** clé, avec le résultat et la vérification.

Les codes de refus de FS1 (§2.11) valent tels quels. Il s'y ajoute `not_enrolled`, `zone`,
`never_target`, `operator_gesture_missing`, `evidence_mismatch`, `nothing_to_do` et
`beyond_contract` (§3.4). Un
`never_target` ou un `evidence_mismatch` fait une carte critique, décidée par le code.

### 3.4 Qui tient le droit d'écriture sur Entra ID

| Identité | Sur Entra ID |
|---|---|
| la watch | **aucune écriture, jamais.** Les journaux par Log Analytics Reader, comme aujourd'hui. Avec IR1a, une lecture de Graph pour écrire le plan et vérifier le geste d'un humain, quatre permissions d'application : `Application.Read.All` (les identifiants, l'état et les rôles d'application d'une application ou d'un principal), `DelegatedPermissionGrant.Read.All` (les octrois délégués d'une application cliente, `oauth2PermissionGrants` : aucune des trois autres ne les lit), `RoleManagement.Read.Directory` (les attributions de rôles d'annuaire, actives et éligibles), `User.Read.All` (`signInSessionsValidFromDateTime`) — droits exacts à mesurer (hypothèse 10), les commandes dans `docs/operations.md` |
| la console, le bot | aucune (FS1 : lecteurs) |
| l'exécuteur de restore (FS1g) | aucune |
| **l'exécuteur d'identité** | `Application.ReadWrite.OwnedBy`, et la **propriété** de chaque application inscrite et de son principal, posée par IDI1 (Celebrimbor), jamais par lui ; `User.RevokeSessions.All`, borné par le code aux utilisateurs inscrits (Q3) ; **User Administrator à la portée de l'unité administrative du banc**, avec Directory Readers au tenant que la doc exige pour qu'un principal s'en serve, et `User.EnableDisableAccount.All` + `User.Read.All` si l'unité n'est pas restreinte (§3.6) ; Attribute Assignment Reader à la portée de l'ensemble d'attributs d'Eregion (§3.6) ; Log Analytics Reader sur le workspace, pour relire la preuve |
| l'opérateur | son propre compte, avec ses rôles (activés par PIM là où c'est possible) : c'est lui qui retire un rôle ou un consentement, depuis le plan |

**Refusés à toute identité d'Eregion**, dits dans `docs/operations.md` (« Identités Azure ») et
vérifiés en code :
- les permissions `RoleManagement.ReadWrite.Directory`, `RoleEligibilitySchedule.ReadWrite.Directory`,
  `RoleAssignmentSchedule.ReadWrite.Directory`, `AppRoleAssignment.ReadWrite.All`,
  `DelegatedPermissionGrant.ReadWrite.All`, `Application.ReadWrite.All`, `Directory.ReadWrite.All` ;
- les rôles Global Administrator, Privileged Role Administrator, Privileged Authentication
  Administrator, et Application Administrator, Cloud Application Administrator ou User
  Administrator à la portée du tenant. User Administrator n'est permis qu'à la portée de l'unité
  du banc, et nulle part ailleurs.

La raison est dans la doc : chacune permet d'agir comme une autre entité ou de s'accorder des
privilèges (les mises en garde citées au §2, et pour `Application.ReadWrite.All` : « Permissions
that allow managing credentials […] allow an application to act as other entities, and use the
privileges they were granted »). Une identité d'Eregion qui les tiendrait tiendrait le tenant.

**Le contrat, vérifié au démarrage**, comme celui d'Orodruin (SEC11 : tout autre droit le rend
passif). L'exécuteur lit ses propres permissions d'application
(`GET /servicePrincipals/{lui}/appRoleAssignments`) et ses rôles d'annuaire
(`GET /roleManagement/directory/roleAssignments?$filter=principalId eq '<lui>'`). Il refuse
d'écrire, `beyond_contract`, s'il tient un droit de la liste refusée, un droit qu'il ne connaît pas,
un User Administrator à une autre portée que `/administrativeUnits/<l'unité du banc>` (son `id`
épinglé dans son environnement, jamais cherché par son nom), ou s'il ne peut pas lire les siens
(fermé). Hypothèse à mesurer : les droits qu'il faut pour lire
les siens.

**Fait par IR1b** (`glorfindel/providers/azure/identity_contract.py`). Ce que le code a précisé :
- le **jeton Graph** est lu d'abord, sans appel : un jeton d'application (pas de `scp`), du tenant
  et de l'application déclarés, ses `roles` et ses `wids` dans la liste ; puis Graph, en lecture
  seule : ses permissions (chacune nommée par sa ressource, Microsoft Graph seule), ses rôles
  d'annuaire actifs (chacun à sa seule portée) et éligibles (aucun : `roleEligibilityScheduleInstances`,
  sans `$expand` ; sur un tenant sans licence PIM, Graph y répond `400` `AadPremiumLicenseRequired` —
  mesuré le 06/11 —, aucun rôle éligible ne peut exister : cette seule réponse vaut « aucun », dite
  dans `Verdict.notes`, toute autre laisse le contrat `passive` ; IDI1p, la règle partagée avec la
  garde d'IDI1, `no_pim_license`), ses groupes (aucun : un groupe peut porter un rôle), et **ce qu'il possède** — des
  applications et leurs principaux, jamais lui-même ni une identité de `never_target`, ni une
  identité privilégiée (Q6, jugée par `privilege_refusal` d'IDI1 lui-même : le principal de chacune
  ne tient ni rôle d'annuaire, actif ou éligible, ni groupe, ni aucune permission d'application, et
  ne possède rien à son tour ; au-delà de 20 objets possédés, passif, une mesure d'IR1e ;
  ni ses rôles Azure ni ses consentements délégués ne sont lus, la limite d'IDI1) : posséder une
  identité, c'est pouvoir agir comme elle, et ce serait un droit en trop ;
- `wids` ne porte que les rôles au tenant : User Administrator ou Attribute Assignment Reader qui
  y figure (par un groupe compris) est un rôle borné tenu au tenant, refusé ;
- un rôle se reconnaît à l'`id` de sa définition, celui de son modèle pour un rôle intégré —
  jamais à son nom, ni à son `templateId`, qu'un rôle personnalisé peut choisir ;
- une permission n'est tenue que si le jeton **et** ses attributions la disent ; un droit qui
  manque n'arme ni ne désarme, il retire les verbes qui en ont besoin (`VERB_RIGHTS`, `allows`) ;
- l'exécuteur ne prend que son certificat, jamais `DefaultAzureCredential` : sur Imladris, le point de
  jeton de la VM répondrait, et son identité est celle de la watch ;
- son identifiant d'application rejoint `never_target` (`EREGION_IDENTITY_EXECUTOR_CLIENT_ID`) ;
- son application est dans l'état d'Imladris (`infra/glorfindel-host/identity_executor.tf`) : les deux
  permissions de Graph et Log Analytics Reader sur le workspace. Ses rôles d'annuaire bornés
  viennent d'IDI1b (Celebrimbor), la propriété des applications inscrites d'IDI1.

**Sur Imladris**, l'exécuteur est un conteneur à qui le point de jeton de la VM est coupé (FS1, Q3,
décision du 04/11). Il a donc son propre principal, avec un certificat dont la clé est tirée sur
l'hôte, dans un répertoire que lui seul monte. FS1 l'a noté (son hypothèse 4) : un certificat volé
s'utilise **depuis n'importe où**. L'accès conditionnel pour les identités de charge de travail
pourrait le borner à l'adresse d'Imladris (**hypothèse**, licence à vérifier) : c'est un point ouvert
(§4).

### 3.5 Ne jamais viser Glorfindel, Orodruin, ni l'opérateur

**La liste `never_target`**, comme `NEVER_BLOCK_SHIPPED` pour les adresses
(`glorfindel/response/policy.py:105-109`) : ce qui est livré, puis ce que la configuration ajoute.
Elle tient :
- les identités de Glorfindel : chaque `*_AZURE_CLIENT_ID` des services (watch, console, bot,
  exécuteur de restore, exécuteur d'identité), `GLORFINDEL_OWN_CALLERS`, l'identité managée d'Imladris ;
  et pour chacune, l'objet de l'application **et** celui du principal (C2 l'a appris : l'objet de
  l'application n'est pas dans le jeton, `entra.py:38-39`) ;
- l'identité d'Orodruin (une sortie de l'état d'`infra/orodruin`) et le principal d'Annatar ;
- les opérateurs et les comptes de secours, nommés par l'opérateur (`never_target` dans
  `glorfindel-config.yaml`, par `id` d'objet) ;
- toute application dont le propriétaire est Microsoft (`appOwnerOrganizationId`), et le principal
  de la ressource d'un consentement ;
- toute identité qui tient un rôle de `PRIVILEGED_ROLES` : sa réponse revient à un humain qui a ce
  niveau.

**Fermée** : une liste illisible refuse tout, comme `never_block` (`policy.py:116-120`, `:143-152`). Un `id`
qu'on ne sait pas rattacher à son application et à son principal est refusé.

**Trois verrous** :
1. **La watch** n'écrit jamais de proposition sur une cible de la liste : son plan devient une
   étape pour l'humain.
2. **L'exécuteur** la refuse, `never_target`, et c'est une carte critique : une proposition qui
   la vise est signée par la watch, donc quelque chose ne va pas.
3. **Entra ID** : l'exécuteur n'est propriétaire d'aucune de ces identités, et
   `Application.ReadWrite.OwnedBy` lui vaut un 403. Aucun opérateur ni compte de secours n'est
   membre de l'unité du banc, donc son User Administrator borné ne les atteint pas.
   **Ce verrou n'existe pas pour `entra_revoke_sessions`** si sa permission vaut pour tout le
   tenant (hypothèse 4) : là, seuls le code, l'inscription et le débit tiennent. C'est dit, et
   c'est ce que la mesure au banc doit trancher (décision du Q3).

**Quand la cible est Glorfindel** (`GlorfindelManaged`, `GlorfindelIdentity`) : jamais
l'exécuteur. Un attaquant qui ajoute un identifiant à l'application de la watch ne doit pas
pouvoir faire désactiver la watch par Eregion. La réponse est le renouvellement de ses
identifiants, un geste de l'opérateur, et la carte le dit.

**Quand la cible est l'exécuteur lui-même** : refusé, carte critique. Il ne se désactive pas et ne
se retire rien.

**Mesuré au banc le 14/11, corrigé par IR1f (#828).** Le geste de Jonathan qui donne à la watch ses
quatre lectures de Graph fait quatre « Add app role assignment to service principal ». Leur cible
est le principal de Microsoft Graph, et leur client, la watch, n'est que dans `ClientId`. La carte
n'était pas marquée, et son plan proposait d'abord de désactiver la watch. Ce que le plan fait
depuis :
- **le client d'un consentement est comparé aux identités de Glorfindel**, comme sa cible
  (`entra.target_ids`) : la carte est `GlorfindelManaged`, critique, et elle le dit (« une identité
  de la défense ») ;
- **une identité de la défense n'est jamais coupée d'office**. C'est l'identité de Glorfindel, par
  ses marques, ou une identité que `never_target` liste et qu'une étape désactiverait ou dont elle
  révoquerait les sessions. La première étape dit ce qu'il faut vérifier : que le geste est celui
  de l'opérateur, et pourquoi. Chaque autre étape ne vaut que s'il ne l'est pas : facultative, elle
  n'est jamais comptée par Vérifier. La désactivation de Glorfindel n'y est jamais. Une liste
  illisible ne nomme personne : rien n'est retiré, chaque verbe reste une étape de l'humain, avec
  sa raison ;
- **un auteur que `never_target` liste** (un opérateur) est dit protégé, et **aucune étape ne le
  coupe** : ni sa désactivation, ni la révocation de ses sessions. Ce qu'on lui a ajouté se retire
  encore, comme une étape de l'humain avec la raison de `never_target`. C'est le cas d'un
  principal listé qui s'ajoute un identifiant à lui-même, la persistance classique d'un identifiant
  volé : Vérifier dit « pas tenu » tant que l'identifiant est là (relecture d'IR1f). Un verbe de
  l'humain sur une identité de la liste dit aussi sa raison, et plus seulement ceux de
  l'exécuteur. Un prédicat qui n'est pas la liste (sans `listed`) ne protège personne ;
- **l'heure de l'événement** est lue comme `azure-monitor-query` rend `TimeGenerated`, un
  `datetime` dont le `str()` a une espace à la place du `T`. Elle est réécrite en UTC avec un `Z`,
  ce qui permet de vérifier la révocation des sessions. Absente ou illisible, le plan le dit, et
  Vérifier répond « illisible », jamais « tenu » ;
- la carte, la console et Discord disent qui est protégé et pourquoi (`protected`, `event_at_why`
  du plan). Ils l'intitulent « Identité de la défense » pour Glorfindel seul (`defense:
  "glorfindel"`) et « Identité protégée » pour toute autre (`"listed"`, ou un auteur protégé) ; Discord,
  en anglais depuis ENG1b, « The defense's identity » et « Protected identity ».
  L'exemple des lectures de Graph de la watch n'est donné que pour un consentement accordé à
  Glorfindel.

### 3.6 L'unité administrative du banc, et l'inscription d'un utilisateur de test (IDI1b)

La décision du Q2 donne à l'exécuteur la désactivation d'un **utilisateur de test**, par un User
Administrator borné à une unité administrative du banc. Ce qui suit décrit cette unité ; ce qui
vient de la doc est cité, le reste est une proposition pour IDI1b.

**Ce qu'est une unité administrative** (doc, « Administrative units ») : un conteneur d'objets
d'Entra ID, qui « can contain only users, groups, or devices ». Un rôle attribué à sa portée ne
vaut que pour ses membres : « role permissions apply only when managing members of the
administrative unit itself, and don't apply to tenant-wide settings or configurations » (doc,
« Assign Microsoft Entra roles »). Les unités ne s'imbriquent pas. Un groupe ajouté y entre seul,
sans ses membres (doc).

**Une unité restreinte** *(proposé)*. Une unité administrative peut être créée « à gestion
restreinte » (doc, « Restricted management administrative units ») :
- seuls les administrateurs attribués **à sa portée** modifient ses membres. Global Administrator
  et Privileged Role Administrator au tenant ne les modifient pas ; ils gèrent l'unité elle-même
  (ses membres, ses attributions), et se donner un rôle à sa portée est « an auditable event »
  (doc) ;
- « If you assign Microsoft Graph application permissions to the application, those permissions
  won't apply because it's restricted » ; il faut un rôle à la portée de l'unité (doc). Les
  permissions larges qu'une identité d'Eregion tiendrait ne touchent donc pas ses membres : seul
  le rôle borné les touche ;
- chaque entrée et chaque sortie d'un membre, et chaque rôle attribué à sa portée, s'écrit dans
  `AuditLogs` (catégories `AdministrativeUnit` et `RoleManagement`, doc) : C2 peut les lire ;
- ses limites (doc) : le caractère restreint se fixe **à la création** et ne change plus ; ses
  membres ne se gèrent ni par PIM ni par les autres outils de gouvernance ; à sa suppression, les
  protections peuvent mettre 30 minutes à se lever ; 100 unités restreintes au plus par tenant.

Pourquoi restreinte : les utilisateurs de test ne sont modifiables que par le rôle borné, et
l'inscription (l'appartenance) devient un geste d'administrateur tracé. **Ce que ça coûte** : la
permission `User.RevokeSessions.All` ne s'appliquerait pas à ses membres, et une révocation
passerait par le rôle borné (hypothèse 12). La décision du Q3 se mesure donc aussi ici.

**Qui la crée** : Celebrimbor (`infra/terraform/`), dans un fichier désactivé par défaut, comme
`entra_logs.tf`. Le plan et l'apply sont faits par Jonathan, avec un compte Privileged Role
Administrator. Le fichier crée :
- l'unité, restreinte, dont le nom dit le banc ; son `id` sort en `output`, et c'est cet `id`,
  jamais le nom, que l'exécuteur et la garde d'IDI1b épinglent ;
- un ou plusieurs utilisateurs de test, sans aucun rôle, sans licence au-delà du nécessaire, et
  leur appartenance à l'unité ;
- le User Administrator à la portée de l'unité (`directoryScopeId: /administrativeUnits/<id>`), et
  Directory Readers au tenant, pour le principal de l'exécuteur : la doc dit qu'un principal de
  service ne se sert d'un rôle borné qu'avec une lecture du répertoire au tenant.

**Hypothèse 13, tranchée dans IDI1b** (le schéma du fournisseur verrouillé, `azuread` 3.10.0) : il ne
sait pas créer une unité restreinte (`azuread_administrative_unit` n'a pas `isMemberManagementRestricted`),
ni un ensemble d'attributs, ni une définition, ni l'attribut sur un utilisateur. L'unité et l'ensemble
se créent donc par l'API de Graph (`POST /directory/administrativeUnits` avec
`"isMemberManagementRestricted": true`, `POST /directory/attributeSets`,
`POST /directory/customSecurityAttributeDefinitions`), une fois, par `make celebrimbor-unit-prepare` ;
l'attribut sur chaque utilisateur, par `PATCH /users/<id>`, que Terraform lance avant l'appartenance.
L'appartenance et les rôles de l'exécuteur restent en Terraform.

**Le rôle à sa portée, et ses limites** :
- User Administrator, à cette portée, « Can manage all aspects of users and groups, including
  resetting passwords for limited admins within the assigned administrative unit only » (doc) ;
- une partie de ses permissions ne vaut que pour un membre **sans rôle** : la doc liste la lecture
  et la modification des méthodes d'authentification, la réinitialisation du mot de passe, les
  propriétés sensibles, la suppression. Un utilisateur de test sans rôle (décision du Q6) reste
  donc à sa portée, et un utilisateur qui en aurait un sortirait de ce que l'exécuteur peut faire ;
- **ce qu'il ouvre** : l'exécuteur compromis pourrait réinitialiser le mot de passe d'un
  utilisateur de test, et le prendre. C'est pourquoi l'unité ne contient que des utilisateurs de
  test, jamais un groupe, et aucun ne tient de rôle ni de droit (§4) ;
- **plus étroit, à mesurer** : un rôle personnalisé, borné à l'unité, qui ne porterait que
  l'activation, la désactivation et l'invalidation des jetons d'actualisation d'un utilisateur
  (**hypothèse** : les noms de ces permissions de rôle personnalisé). La décision dit User
  Administrator ; un rôle plus étroit se proposerait à Jonathan après la mesure ;
- **la licence** : « Microsoft Entra ID P1 license for each administrative unit administrator »
  (doc). **Hypothèse** : ce qu'elle veut dire pour un principal de service, à vérifier sur le
  tenant du banc, comme la licence des journaux de connexion (C2).

**Comment un utilisateur de test s'inscrit (IDI1b)**. Un utilisateur n'a pas de `tags`, et O0 ne
lit que des tags d'ARM (`eregion_core/inscription.py:36-37`). Pour une VM, l'inscription tient en
deux moitiés qui doivent s'accorder : la VM et son groupe de ressources portent tous deux
`eregion-target=<banc>`, et la zone (`enrollment`, `inscription.py:158-184`). Pour un utilisateur, la même
forme *(proposé)* :
1. **l'appartenance à l'unité du banc**, l'équivalent du groupe de ressources : posée par
   Celebrimbor, lue par son `id` épinglé ;
2. **la même clé que sur ARM**, `eregion-target=<banc>` et `eregion-zone=<zone>`, portée par
   l'utilisateur lui-même. Le support proposé : un **attribut de sécurité personnalisé**, dans un
   ensemble d'attributs d'Eregion. La doc dit qu'il vaut pour les utilisateurs et les principaux
   de service, qu'il est gratuit, et que sa lecture et son écriture ont leurs propres rôles :
   « By default, Global Administrator and other administrator roles do not have permissions to
   read, define, or assign custom security attributes ». **User Administrator ne l'écrit donc
   pas** : l'exécuteur ne peut ni inscrire ni désinscrire un utilisateur. Les noms d'attribut
   n'admettent pas le tiret (doc) : la clé `eregion-target` s'y écrit sous un nom sans tiret, et
   la garde fait la correspondance.

Un utilisateur dont une moitié manque, dont les deux moitiés ne s'accordent pas, sans zone, d'un
autre tenant, ou qui tient un rôle, est refusé : la même garde que pour une VM. Un opérateur ou un
compte de secours n'est jamais membre de l'unité, et la garde le vérifie contre `never_target`.
Le même attribut pourrait inscrire un principal de service (IDI1) : à proposer dans ce lot, contre
les `tags` d'une application que #546 envisage.

---

## 4. Le modèle de menace

Ce que le nouveau droit ouvre, selon la position de l'attaquant. Le droit en jeu, c'est celui de
l'exécuteur : retirer un identifiant et désactiver un principal **sur les applications dont il est
propriétaire**, gérer **les utilisateurs de l'unité du banc** (User Administrator borné), et
révoquer des sessions (décisions des Q2 et Q3).

| Position | Ce qu'il pourrait faire avec ce droit | Ce qui le tient | Ce qui reste |
|---|---|---|---|
| **La console** (son jeton, sa clé de file) | demander un verbe d'identité | il ne peut viser qu'une proposition que la watch a signée, avec ses paramètres à elle ; l'exécuteur rejoue l'inscription, `never_target`, le débit, la preuve et l'état ; un verbe lourd ou irréversible (retirer un secret, désactiver un principal ou un utilisateur) exige la clé de l'opérateur et le nom tapé sur son poste (décision du Q4) | approuver un verbe léger en attente : retirer un certificat ajouté, réactiver, révoquer les sessions d'un utilisateur inscrit, dans le débit |
| **Le bot** | idem | aucun verbe d'identité pour le bot : il montre, il n'agit pas (décision du Q5) ; une demande d'identité de son répertoire est une carte critique | rien |
| **La watch** (sa clé, son hôte) | forger une proposition sur n'importe quelle cible | une proposition n'est qu'une proposition : un humain l'approuve ; l'exécuteur relit la preuve lui-même dans les journaux, avec sa propre identité (`evidence_mismatch`) ; inscription et `never_target` relus chez lui | la lecture de Graph d'IR1a : l'énumération du tenant (I) |
| **L'exécuteur** (son certificat volé, son conteneur) | retirer les identifiants et désactiver les applications inscrites ; révoquer les sessions de tout utilisateur (si la permission vaut pour tout le tenant : hypothèse) ; **créer des applications** (`OwnedBy` le permet) ; **ajouter un identifiant à une application qu'il possède et agir comme elle** ; désactiver un utilisateur de test, ou **réinitialiser son mot de passe et le prendre** (User Administrator borné) | rien ne lui permet de s'accorder un droit (la liste refusée, vérifiée au démarrage) ; une application ou un utilisateur inscrits ne tiennent aucun privilège (décision du Q6), donc agir comme eux ne donne rien ; il ne peut ni inscrire ni désinscrire un utilisateur (l'appartenance à l'unité restreinte et l'attribut de sécurité ne sont pas à sa portée, §3.6) ; chaque écriture d'Entra sous son identité sans reçu est une carte critique (IR1d, comme SID1 pour Run Command) ; un identifiant ajouté par lui est vu par C2, acteur marqué `GlorfindelIdentity` | un déni de service sur les identités du banc, et des déconnexions en masse (Q3) ; le certificat utilisable hors d'Imladris tant que l'accès conditionnel ne le borne pas |
| **Root sur Imladris, ou sa clé SSH** | tout ce que tient l'exécuteur | le même périmètre que ci-dessus : rien qui accorde un droit | ce qui est déjà ouvert sur Imladris (§5 du modèle) |
| **Le contenu des journaux** (un nom d'application, un événement provoqué) | faire proposer une action sur une identité légitime | une proposition ne vise que la cible de l'événement, par son `id`, jamais par son nom ; pour viser une application de production, il faut déjà l'avoir compromise, et la proposer est alors juste ; un humain approuve | le bruit : des cartes, jamais une action |
| **Un rejeu** | rejouer une demande ou une proposition | le nonce de FS1, une proposition consommée une fois | — |
| **D** : l'exécuteur arrêté | aucune action d'identité | le plan reste sur la carte : l'humain l'exécute avec son compte, et Eregion vérifie | une perte de disponibilité, assumée comme pour la watch (FS1 §2.13) |
| **R** : une action sans trace | — | la demande, le reçu signé, et la ligne d'`AuditLogs` qu'Entra écrit lui-même, hors de l'hôte | — |

**Le point qui pèse le plus**, et qu'IDI1 porte (décision du Q6) : être propriétaire d'une
application, c'est pouvoir lui ajouter un identifiant, donc agir comme elle ; gérer un utilisateur,
c'est pouvoir réinitialiser son mot de passe. L'exécuteur ne doit posséder ou gérer que des
identités qui ne tiennent rien de plus que lui. **L'inscription refuse donc toute identité qui a un
rôle privilégié ou une permission de Graph en écriture**, et la garde de l'exécuteur le relit avant
chaque verbe : une identité qui en a gagné un depuis son inscription est refusée (`not_enrolled`),
et c'est une carte.

**Ce que le lot qui ferme IR1c écrit dans `docs/design/modele-de-menace.md`** :
- **§5, la ligne « E »** des identités : l'exécuteur d'identité, ses droits, la liste refusée, le
  contrat au démarrage ; « jamais une identité, un rôle » reste vrai pour la watch et Imladris ;
- **§5, « Ouvert »** : l'accès conditionnel du certificat de l'exécuteur ; la portée de
  `User.RevokeSessions.All` ;
- **§5, le banc** : l'unité administrative restreinte du banc, son rôle borné, l'attribut
  d'inscription (IDI1b) ;
- **§1** et **§3** : les verbes d'identité de la console, selon leur poids, la clé de l'opérateur
  pour les verbes lourds, et rien pour le bot ;
- **§2** : le répertoire des demandes d'identité, l'état et les reçus de l'exécuteur.

---

## 5. Les hypothèses à mesurer

Tirées de la documentation, jamais mesurées ici. Chacune se mesure sur le tenant du banc, avec
Jonathan, avant d'être écrite comme un fait.

1. `Application.ReadWrite.OwnedBy` permet `removePassword`, le `PATCH` de `keyCredentials`, le
   `DELETE` d'un identifiant fédéré et le `PATCH` d'`accountEnabled` sur une application et un
   principal dont l'exécuteur est propriétaire, et donne un 403 sur tout autre.
2. Être propriétaire de l'application suffit pour son principal de service, ou il faut être
   propriétaire des deux objets.
3. Le `PATCH` de `keyCredentials` accepte la collection relue (avec `key` par `$select`) moins un
   élément, sans perdre les autres ; il n'a pas de condition de version.
4. `User.RevokeSessions.All`, en application, vaut pour tout utilisateur du tenant, administrateurs
   compris, et ne se borne pas à une unité administrative (la portée réelle que la décision du Q3
   demande de mesurer).
5. Un User Administrator à la portée de l'unité du banc ne désactive que les membres de l'unité,
   et seulement ceux sans rôle ; dans une unité non restreinte, il lui faut en plus
   `User.EnableDisableAccount.All` + `User.Read.All`, dans une unité restreinte non.
6. Après le retrait d'un identifiant ou la désactivation d'un principal, le jeton déjà émis reste
   valable jusqu'à son expiration (60 à 90 minutes) ; le délai réel de l'effet.
7. ~~`AADServicePrincipalSignInLogs` nomme l'identifiant qu'une connexion a utilisé.~~ **Mesurée le
   21/11 (E7 d'ID1, E-5)** : `ServicePrincipalCredentialKeyId` est rempli sur 5 connexions sur 5
   (`clientAssertion`), et son empreinte est celle du `keyId` du certificat utilisé (comparée à
   `az ad app credential list`). La règle livrée `entra-sp-unusual-signin` ne gardait pas la colonne :
   le plan proposait toujours `entra_disable_principal`. **CRD1 (#1011)** : la requête garde les
   identifiants des connexions du groupe (`CredentialKeyIds = make_set(ServicePrincipalCredentialKeyId, 5)`),
   le plan lit ce texte JSON (`entra_items.used_credential`) ; un seul `keyId` → son retrait, plusieurs
   ou aucun, ou une connexion fédérée (`FederatedSignIns`) → la désactivation (§6, le tableau des
   verbes) ; `never_target` est demandé au sujet de la connexion (le principal, son application).
8. Les codes d'erreur d'une connexion refusée après chaque action, lisibles dans les journaux.
9. Les noms d'opération de `AuditLogs` pour chaque écriture de l'exécuteur, et leur latence
   (pour IR1d).
10. Les droits qu'il faut à l'exécuteur pour lire ses propres permissions, ses rôles, ses groupes et
    ceux de ce qu'il possède (le contrat, IR1b : Directory Readers est celui qu'il attend ; s'il ne
    lit pas les instances éligibles de PIM, le contrat ne s'arme jamais — un tenant sans licence PIM
    répond `400` `AadPremiumLicenseRequired`, mesuré le 06/11 : lu comme « aucun », dit, IDI1p), et
    à la watch pour lire le plan (IR1a).
11. L'accès conditionnel pour les identités de charge de travail : ce qu'il borne (l'adresse), et
    sa licence.
12. Dans une unité restreinte, `User.RevokeSessions.All` ne touche pas ses membres, et le User
    Administrator borné révoque leurs sessions. Si c'est le cas, la permission large n'atteint plus
    que des utilisateurs non inscrits, que le code refuse déjà : la retirer serait alors à proposer
    à Jonathan.
13. ~~Le fournisseur `azuread` de Terraform crée une unité restreinte, son rôle borné et les
    attributs de sécurité personnalisés ; sinon, l'API de Graph.~~ **Tranchée (IDI1b, sur le schéma
    d'`azuread` 3.10.0)** : le rôle borné, oui (`azuread_directory_role_assignment`,
    `directory_scope_id`) ; l'unité restreinte et les attributs, non — par l'API de Graph.
14. La licence P1 qu'exige un administrateur d'unité, pour un principal de service.
15. Un attribut de sécurité personnalisé se lit par Attribute Assignment Reader à la portée de son
    ensemble, et aucun rôle de l'exécuteur ne l'écrit.

---

## 6. La suite en lots

En jours de travail effectif, à ±50 %, comme la ROADMAP.

| Lot | Contenu | Attend | Sessions | Estimation |
|---|---|---|---|---|
| **IR1a** (fait, 05/11) | **Le plan et sa vérification, en lecture seule.** Le plan écrit par le code sur chaque carte `identity_change` (§3.2), avec ses paramètres lus dans Graph ; les commandes complètes, sans `<id>` à chercher ; le bouton **Vérifier**, qui relit Graph et dit « tenu » ou « pas tenu », noté au fil. La liste `never_target` dans `eregion_core/` (partagée avec IDI1). `IDENTITY_ACTIONS` disjoint d'`AUTONOMOUS_ACTIONS`. Graph seulement dans `glorfindel/providers/azure/` (`test_provider_boundary.py`). Un faux Graph, des tests, des mutants. | rien pour le code ; ID1 pour la mesure | Glorfindel, Console | 3–4 j |
| **IR1b** (fait, 05/11) | **Le contrat de l'exécuteur** : la liste refusée, la lecture de ses droits, `beyond_contract` ; `docs/operations.md` (« Identités Azure ») ; l'application de l'exécuteur en Terraform, désactivée par défaut, ses permissions consenties par Jonathan. | IR1a | Glorfindel, Infra | 2 j |
| **IR1f** (#828, 14/11) | **Le plan ne coupe jamais la défense** (§3.5, mesuré au banc) : le client d'un consentement comparé aux identités de Glorfindel ; une identité de la défense jamais désactivée d'office, la vérification d'abord ; un auteur de `never_target` dit protégé, jamais visé ; l'heure de l'événement lue comme `azure-monitor-query` la rend. | IR1a | Glorfindel, Console | 1 j |
| **IDI1b** | **L'inscription d'un utilisateur de test** (§3.6) : l'unité administrative restreinte du banc, ses utilisateurs de test sans rôle, le User Administrator à sa portée et Directory Readers pour l'exécuteur, l'ensemble d'attributs d'Eregion, en Terraform de Celebrimbor désactivé par défaut (plan et apply par Jonathan) ; la garde en deux moitiés (l'appartenance, l'attribut), la même que pour une VM ; tests sans réseau, mutants. | IDI1 (#546) | Infra, Glorfindel | 2–3 j |
| **IR1c** (découpé le 01/12 pour le tenant de test, redécoupé le 02/12 selon les réponses de Jonathan : IR1ca à IR1ci, §9.7) | **L'exécuteur d'identité** : les verbes du §3.3, la vérification de la demande et de la proposition, les gardes (inscription, zone, `never_target`, débit, clé de l'opérateur, preuve, état), l'état pour le retour, les reçus signés, les cartes critiques. Les verbes déposés par la console, la commande du poste pour les verbes lourds. | FS1a, FS1b (la file), FS1g (le modèle d'exécuteur), IDI1 et IDI1b (l'inscription et la propriété), IR1b | Glorfindel, Console | 5–7 j |
| **IR1d** | **L'exécuteur surveillé** : toute écriture d'Entra sous son identité sans reçu est une carte critique, comme SID1 pour Run Command ; le modèle de menace (§4). | IR1c, ID1 | Glorfindel | 1–2 j (estimé le 05/11 ; 2–3 j au §9.7, le 02/12) |
| **IR1e** | **Au banc, avec Jonathan** : les journaux d'Entra allumés et mesurés (ID1), une application et un utilisateur de test inscrits (IDI1, IDI1b), une technique d'une bibliothèque publique sur eux (R2) ; puis le plan, l'approbation, l'exécution, la vérification et le retour, chacun mesuré ; la portée réelle de la révocation des sessions (Q3) ; les hypothèses du §5. | IR1c, ID1, IDI1, IDI1b, R2 | Tests, Glorfindel | gestes |

**Ce qui vient d'abord** : IR1a. Il rend la carte utile tout de suite (des commandes complètes,
une vérification), sans aucun droit d'écriture, et il sert de repli à tout le reste : quand
l'exécuteur est arrêté ou qu'un verbe lui est refusé, c'est le plan qui reste.

**Ce qui attend ID1** (les journaux allumés) : toute mesure. Les tests d'IR1a et d'IR1c tournent sur
un faux Graph et de faux journaux, mais rien ne dit que les colonnes, les noms d'opération et les
latences sont les bons avant ID1.

**Ce qui attend IDI1** (#546) : toute écriture. Sans identité inscrite, aucune cible n'est permise,
et l'exécuteur n'est propriétaire de rien. IDI1 doit aussi porter : la propriété donnée à
l'exécuteur, le refus d'inscrire une identité qui tient un rôle privilégié ou une permission de
Graph en écriture (décision du Q6), et la liste `never_target`, partagée. **IDI1b** (§3.6) porte
l'utilisateur de test, qui n'a pas de `tags` : l'appartenance à l'unité du banc et la clé d'ARM
transposée en attribut de sécurité. Les verbes sur un utilisateur attendent IDI1b.

**Pour IR1c** (relecture d'IR1a, 05/11) : les étapes en texte (`entra_plan.steps_text`, que lisent la TUI et `glorfindel pending`) écrivent tel quel un nom choisi par un attaquant ; un nom qui contient des accents graves peut y dessiner un faux bloc de commande. La console échappe ce texte et le bot le traite en Markdown, mais la sortie en terminal non : IR1c le neutralise (les noms hors des accents graves, ou échappés) avant qu'un verbe ne parte d'une carte.

**Ce qui n'est pas prévu** : le retrait d'un rôle ou d'un consentement par Eregion (décision du
Q2) ; la réinitialisation d'un mot de passe ; un utilisateur hors de l'unité du banc ; une identité
managée ; un rôle Azure (ARM).

---

## 7. Questions pour Jonathan

Une à la fois, l'option recommandée en premier. Elles sont gardées telles qu'elles ont été posées ;
Jonathan les a tranchées le 05/11 (la section finale).

**Q1. Qui exécute une écriture sur Entra ID ?**
1. **Un exécuteur d'identité à part**, séparé de la watch et de l'exécuteur de restore, sur le
   modèle de FS1g *(recommandé)*. Raison : la watch agit seule et lit du texte de l'attaquant ;
   l'exécuteur n'a aucun chemin autonome, il relit la preuve lui-même, et ses droits ne se mêlent
   pas à ceux du restore. Ce que ça change : un service et un principal de plus, avec un
   certificat sur Imladris (IMDS coupé, FS1 Q3).
2. **L'exécuteur de restore de FS1g, élargi** à l'identité. Ce que ça change : un service de moins,
   mais une seule identité qui tient le restore et l'écriture sur Entra ID ; sa compromission
   ouvre les deux.
3. **Personne dans Eregion** : le plan, les commandes et la vérification (IR1a) seulement ;
   l'humain exécute tout avec son compte. Ce que ça change : aucun droit d'écriture nouveau, mais
   aucune action en un geste, et la réponse dépend d'un humain qui tape juste.
4. **La watch.** Ce que ça change : le plus simple, mais un droit sur Entra ID à portée de toute
   décision autonome détournée, contre la règle de SEC7. Déconseillé.

**Q2. Quels verbes Eregion exécute-t-il lui-même ?**
1. **Retirer un identifiant, désactiver et réactiver un principal, révoquer des sessions**, sur
   des identités inscrites ; le retrait d'un rôle ou d'un consentement reste un plan, que l'humain
   exécute avec son compte ; en zone `production`, le retrait d'un secret reste aussi un plan
   *(recommandé)*. Raison : tout tient dans `Application.ReadWrite.OwnedBy`, borné à ce qu'IDI1
   inscrit, et aucun droit ne permet de s'en accorder d'autres. Ce que ça change : les deux
   réponses au rôle et au consentement restent manuelles, mais vérifiées.
2. **Les mêmes, plus la désactivation d'un utilisateur de test**, par un User Administrator à la
   portée d'une unité administrative (hypothèse 5). Ce que ça change : un rôle d'administrateur de
   plus, à mesurer, et une licence peut-être.
3. **Les cinq**, rôle et consentement compris. Ce que ça change : l'exécuteur tiendrait
   `RoleManagement.ReadWrite.Directory` et `AppRoleAssignment.ReadWrite.All`, qui permettent de
   s'accorder tout droit : il tiendrait le tenant. Déconseillé.

**Q3. Révoquer les sessions : une permission qui vaut sans doute pour tout le tenant ?**
1. **La donner à l'exécuteur**, le code la bornant aux utilisateurs inscrits et hors de
   `never_target`, avec un débit borné, au banc d'abord *(recommandé)*. Raison : c'est la réponse la
   plus utile contre un jeton volé, et son effet n'est qu'une reconnexion. Ce que ça change : un
   exécuteur compromis peut déconnecter tout le monde, sans rien prendre (hypothèse 4).
2. **La laisser à l'humain** : la révocation reste une étape du plan. Ce que ça change : aucune
   permission large, mais la réponse la plus fréquente reste manuelle.
3. **Attendre la mesure** de l'hypothèse 4 avant de décider. Ce que ça change : IR1c sans ce verbe,
   ajouté plus tard.

**Q4. Le geste d'approbation ?**
1. **Un clic dans la console pour les verbes légers et réversibles** (retirer un certificat ou un
   identifiant fédéré, réactiver, révoquer des sessions) ; **sur le poste de l'opérateur, le nom
   de la cible tapé**, pour les verbes lourds ou irréversibles (retirer un secret, désactiver),
   comme un fil destructif de Dagorlad (DG-b) *(recommandé)*. Raison : une console compromise ne
   fait alors que des gestes légers. Ce que ça change : un terminal pour désactiver.
2. **Tout dans la console**, le nom tapé dans la console pour les verbes lourds. Ce que ça change :
   le plus rapide, mais une console compromise tape aussi le nom.
3. **Tout sur le poste de l'opérateur.** Ce que ça change : le plus sûr, et le plus lent pour un
   geste léger.

**Q5. Le bot ?**
1. **Aucun verbe d'identité** : il montre le plan et le lien vers la console *(recommandé)*.
   Raison : le bot nomme l'humain, il ne le prouve pas (FS1 §3.2). Ce que ça change : un geste de
   plus en pleine urgence.
2. **La révocation des sessions seulement.** Ce que ça change : le geste le plus utile depuis
   Discord, mais un bot compromis déconnecte les utilisateurs inscrits.

**Q6. Quelles identités IDI1 peut-il confier à l'exécuteur (la propriété) ?**
1. **Seulement des identités de test sans privilège** : ni rôle d'annuaire de `PRIVILEGED_ROLES`,
   ni permission de Graph en écriture ; l'inscription refuse les autres, et le dit
   *(recommandé)*. Raison : posséder une application, c'est pouvoir agir comme elle (§4). Ce que
   ça change : une identité de production privilégiée n'a qu'un plan, jamais un verbe de
   l'exécuteur.
2. **Toute identité inscrite**, ses privilèges dits sur la carte. Ce que ça change : la réponse en
   un geste partout, mais l'exécuteur hérite des droits de ce qu'il possède.

---

## 8. Les sources (documentation de Microsoft, lue le 05/11)

- `application: removePassword` — https://learn.microsoft.com/en-us/graph/api/application-removepassword?view=graph-rest-1.0
- `servicePrincipal: removePassword` — https://learn.microsoft.com/en-us/graph/api/serviceprincipal-removepassword?view=graph-rest-1.0
- `application: removeKey` — https://learn.microsoft.com/en-us/graph/api/application-removekey?view=graph-rest-1.0
- `keyCredential` — https://learn.microsoft.com/en-us/graph/api/resources/keycredential?view=graph-rest-1.0
- Delete `federatedIdentityCredential` — https://learn.microsoft.com/en-us/graph/api/federatedidentitycredential-delete?view=graph-rest-1.0
- `user: revokeSignInSessions` — https://learn.microsoft.com/en-us/graph/api/user-revokesigninsessions?view=graph-rest-1.0
- Delete `unifiedRoleAssignment` — https://learn.microsoft.com/en-us/graph/api/unifiedroleassignment-delete?view=graph-rest-1.0
- Create `roleEligibilityScheduleRequest` — https://learn.microsoft.com/en-us/graph/api/rbacapplication-post-roleeligibilityschedulerequests?view=graph-rest-1.0
- Delete `oAuth2PermissionGrant` — https://learn.microsoft.com/en-us/graph/api/oauth2permissiongrant-delete?view=graph-rest-1.0
- Delete `appRoleAssignedTo` — https://learn.microsoft.com/en-us/graph/api/serviceprincipal-delete-approleassignedto?view=graph-rest-1.0
- Update `servicePrincipal` — https://learn.microsoft.com/en-us/graph/api/serviceprincipal-update?view=graph-rest-1.0
- Update `user` — https://learn.microsoft.com/en-us/graph/api/user-update?view=graph-rest-1.0
- Working with users (les actions sensibles, qui peut les faire) — https://learn.microsoft.com/en-us/graph/api/resources/users?view=graph-rest-1.0
- Microsoft Graph permissions reference — https://learn.microsoft.com/en-us/graph/permissions-reference
- Configurable token lifetimes — https://learn.microsoft.com/en-us/entra/identity-platform/configurable-token-lifetimes
- Le flux des identifiants du client (non relu ici, d'où l'hypothèse du §2.2) — https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-client-creds-grant-flow
- Administrative units — https://learn.microsoft.com/en-us/entra/identity/role-based-access-control/administrative-units
- Restricted management administrative units — https://learn.microsoft.com/en-us/entra/identity/role-based-access-control/admin-units-restricted-management
- Assign Microsoft Entra roles (la portée d'une unité administrative) — https://learn.microsoft.com/en-us/entra/identity/role-based-access-control/manage-roles-portal
- Custom security attributes — https://learn.microsoft.com/en-us/entra/fundamentals/custom-security-attributes-overview

---

## Les décisions de Jonathan (05/11)

| Question | Décision |
|---|---|
| Q1, qui exécute | **Un exécuteur d'identité à part**, séparé de la watch et de l'exécuteur de restore, sur le modèle de FS1g. La watch n'écrit jamais sur Entra ID. |
| Q2, les verbes | **Les mêmes, plus les utilisateurs.** Après approbation, sur les identités inscrites, Eregion retire l'identifiant ajouté, désactive puis réactive un principal, révoque les sessions. Il désactive aussi un **utilisateur de test**, par un User Administrator borné à une **unité administrative** du banc (§3.6). Retirer un rôle ou un consentement reste un plan, exécuté par l'humain ; en zone `production`, le retrait d'un secret aussi. |
| Q3, révoquer les sessions | **La permission est donnée**, mais le code la borne aux utilisateurs inscrits, avec un débit limité, et jamais sur un opérateur ni sur un compte de secours. On commence au banc, puis on mesure sa portée réelle (hypothèses 4 et 12). |
| Q4, le geste | **Selon le poids** : un clic dans la console pour un verbe léger et réversible ; le poste de l'opérateur, le nom de la cible tapé, pour un verbe lourd. La désactivation d'un utilisateur est un verbe lourd. |
| Q5, le bot | **Il montre, il n'agit pas** : aucun verbe d'identité. |
| Q6, les identités confiées | **Seulement des identités sans privilège** : l'inscription refuse toute identité qui a un rôle privilégié ou une permission de Graph en écriture. Transmis à IDI1 (#546). |

Ce que ces décisions ajoutent au plan : le lot **IDI1b** (l'unité administrative restreinte du
banc et l'inscription d'un utilisateur de test, §3.6), et dans IR1c la clé de l'opérateur pour les
verbes lourds et le débit des verbes sur un utilisateur.

Les lots, dans l'ordre : IR1a, IR1b, puis IDI1b (après IDI1), IR1c (après FS1a, FS1b, FS1g, IDI1
et IDI1b), IR1d, IR1e (de 13 à 18 jours estimés, hors gestes).

---

## 9. Le premier verbe, sur le tenant de test : ce qui est décidé (IR1c0, #1458, 01/12 ; DOC16, #1489, 02/12)

> **Statut : décidé, le 02/12.** IR1c0 a écrit cette section le 01/12 : un verbe proposé, un
> découpage, et huit questions (Q9.1 à Q9.8). Jonathan y a répondu le 02/12 ; le récapitulatif est
> sur #547. DOC16 l'a réécrite selon ces réponses : elle dit ce qui est décidé, et non plus ce qui
> était recommandé. Ce qui reste ouvert est une
> mesure, au banc (§9.9), ou un détail que son lot fixe, marqué « à figer dans … ». Un point restait à
> concevoir dans son lot, comme Jonathan l'a dit : **la forme du geste de l'opérateur**. IR1ch l'a
> conçue, et l'a écrite au §9.13 avec ce qu'il a écarté ; sa question, la Q9.9 (la garde de la clé de
> l'opérateur sur le poste), est tranchée par Jonathan le 02/12 : une phrase de passe. Les réponses, une
> par une, et ce que chacune change : §9.10. Ce que tout cela devient chez un client : §9.11.
>
> **Règle de lecture**, celle du document. Ce qui est lu dans le code cite son fichier et sa ligne,
> au commit `3a72f30f`. Ce qui est dit de Microsoft (Graph, Entra ID, Lighthouse, les licences) est
> une **hypothèse**, avec sa source (§9.9). Ce lot ne fait aucun appel au dehors : chaque hypothèse
> se mesure au banc, en IR1e.
>
> **Les mots de cette section.**
> - **Le tenant réel** : celui d'Imladris (anciennement H0), de la watch et du banc Celebrimbor.
> - **Le tenant de test** : le tenant dédié de #857, sous un compte Microsoft à part. Rien de réel
>   n'y vit ([`tenant-test-annuaire.md`](tenant-test-annuaire.md)).
> - **La fenêtre A, la fenêtre B** : les deux shells de l'opérateur. A est connectée au tenant réel,
>   B au tenant de test. Aucune variable de l'une ne passe dans l'autre.
> - **`identity`** : le module de l'exécuteur d'identité, sur le modèle de `restore`. Le service du
>   compose s'appelle `identity`, son conteneur `eregion-identity`. Dans la prose : « l'exécuteur
>   d'identité ». Un exécuteur par pouvoir : `restore` restaure, `identity` agit sur Entra ID.
> - **Le lecteur de la watch** : une application du tenant de test, en lecture seule, dont le
>   certificat sert à la watch pour lire l'annuaire de ce tenant (Q9.7).
> - **L'application cible** : l'application inscrite du tenant de test, sur laquelle le verbe agit.
>   Elle ne tient aucun droit, et ne porte aucune charge.

### 9.0 En bref

- **Le verbe** : **désactiver le principal** de l'application cible, puis le **réactiver** (Q9.1).
  Ce sont `entra_disable_principal` et `entra_enable_principal`, déjà dans `IDENTITY_ACTIONS`
  (`glorfindel/response/policy.py:26-34`) et dans `VERB_RIGHTS`
  (`glorfindel/providers/azure/identity_contract.py:122-128`). Aucun verbe nouveau.
- **Son poids** : désactiver est un **verbe lourd**. Il demande la clé de l'opérateur et une
  commande (réponse au Q9.1). La forme retenue par IR1ch (§9.13), celle du §3.2 (décision du Q4,
  05/11) : un humain clique dans la console, puis l'opérateur tape `make identity-act REQUEST=<id>`
  sur son poste, le nom de la cible tapé, et signe avec sa clé. Réactiver est léger : un clic suffit.
- **Le déclencheur, au banc** : un geste de Jonathan (Q9.4). Il ajoute un secret à l'application
  cible, depuis la fenêtre B. La règle du tenant de test le voit, comme ID1 l'a prouvé le 01/12. Il
  retire ce secret à la main, à la fin. Ce n'est pas un scénario d'Annatar.
- **L'exécuteur** : `identity`, une application native du tenant de test. Son processus est un
  conteneur à part sur Imladris, permanent, coupé du point de jeton de la VM (Q9.2). Ses droits :
  `Application.ReadWrite.OwnedBy`, Directory Readers, et Log Analytics Reader sur le groupe du
  workspace d'audit. Rien sur un utilisateur, donc **rien qui demande une licence payante**
  (hypothèses, §9.9).
- **La vérification** : **la watch lit l'annuaire du tenant de test** (Q9.7). Elle relit
  `accountEnabled` après l'acte, par le lecteur de la watch, en lecture seule
  (`Application.Read.All`). C'est la vérification qu'elle fera chez un client.
- **Deux ponts, dits** : Imladris tient désormais deux identifiants du tenant de test. Celui
  d'`identity`, en écriture, dans son seul conteneur. Celui du lecteur, en lecture, dans la watch.
  Aucun ne vaut un jeton du tenant réel. La décision 1 du 01/12 est amendée (§9.3).
- **L'inscription** : deux moitiés qui s'accordent, les étiquettes de l'application et celles du
  groupe du workspace d'audit (Q9.3). **L'interrupteur** : `EREGION_IDENTITY_QUEUE`, à lui seul,
  éteint par défaut (Q9.5).
- **Les fichiers du 05/11** (`infra/glorfindel-host/identity_executor.tf`,
  `infra/terraform/entra_bench_unit.tf`) visent le tenant réel. Ils restent éteints, jamais
  appliqués pour la 1.0, et servent de base pour un client. Leur équivalent pour le tenant de test
  s'écrit dans `infra/dir-tenant/` (Q9.6, §9.4).
- **Le découpage** : dix lots de code, IR1ca à IR1ci puis IR1d, et IR1e au banc (§9.7). Le chemin
  critique tient en 9 à 12 jours de la session Glorfindel, deux lots à la fois, sans les tours de
  relecture (§9.8).
- **Aucune ligne de coupe** (Q9.8). « Les releases sortent quand elles sont prêtes » : la 1.0 sort
  avant le 31/12 si elle est prête, en janvier sinon. Le verbe entre complet, surveillance (IR1d)
  comprise.

### 9.1 Ce qui a changé depuis le 05/11

- **Le tenant de test existe** depuis le 01/12 (TEN2b, [`tenant-test-annuaire.md`](tenant-test-annuaire.md),
  « Décisions du 01/12 »). Il vit sous un compte Microsoft à part. L'opérateur y travaille depuis
  la fenêtre B.
- **La watch le lit par Lighthouse**, `Log Analytics Reader` seul (mesuré à l'apply du 01/12). ID1
  a été prouvé au banc le 01/12, sur un secret ajouté : une carte en détection seule, en 2 minutes
  environ.
- **Lighthouse ne donne pas Graph.** Il délègue des rôles d'Azure, pas d'Entra ID (hypothèse H-a).
  Or le plan d'IR1a et son bouton Verify lisent Graph avec le lecteur par défaut de la watch, celui
  du tenant réel (`glorfindel/agent.py:1140`, `glorfindel/identity_checks.py:20`). Sur une carte du
  tenant de test, ils liraient donc le mauvais tenant, et n'y trouveraient rien. C'est ce que le
  lecteur de la watch répare (Q9.7, IR1cg).
- **IR1b et IDI1b supposent le tenant réel** : l'application de l'exécuteur est dans l'état
  d'Imladris (`infra/glorfindel-host/identity_executor.tf`), l'unité restreinte dans Celebrimbor
  (`infra/terraform/entra_bench_unit.tf`). Rien n'est appliqué. Et le code lit le tenant où agir
  dans une seule variable, `EREGION_TENANT_ID` : le contrat
  (`glorfindel/providers/azure/identity_contract.py:83`) comme la portée d'inscription
  (`eregion_core/inscription.py:460`). La portée lit aussi l'abonnement dans
  `AZURE_SUBSCRIPTION_ID` (`inscription.py:84`), et n'admet qu'un banc `celebrimbor` ou
  `celebrimbor-…` (`_is_known_bench`, dans `eregion_core/inscription.py`).
- **La coupure du point de jeton n'est pas écrite.** `infra/glorfindel-host/deploy.sh` n'a aucune
  règle `DOCKER-USER` : c'est FS1d, décidé au Q3 de FS1
  ([`file-actions-signee.md`](file-actions-signee.md), « Les décisions de Jonathan (04/11) »).
  L'exécuteur de restore refuse donc de démarrer sur Imladris (`glorfindel/restore_executor.py:132`).
  Orodruin a déjà une telle règle, pour le réseau de son bac à sable
  (`infra/orodruin/main.tf:272`) : c'est le modèle. *Depuis IR1cj (#1502)* : la règle est écrite pour
  le réseau `notoken`, par le CD d'Imladris (`infra/glorfindel-host/cd/notoken.sh`, verrou 2 du §9.3).

### 9.2 Le verbe : désactiver le principal, puis le réactiver

**Décidé (Q9.1, 02/12)** : `entra_disable_principal` sur le principal de service de l'application
cible, et son retour, `entra_enable_principal`.

**Ce qu'est le principal.** Une application a deux objets dans Entra ID : l'application (sa
définition, ses identifiants) et son principal de service (son instance dans le tenant). Les jetons
s'émettent pour le principal. Le désactiver, c'est poser `accountEnabled: false` sur lui (§2.5).

**Ce qu'il coupe.** Entra ID n'émet plus de jeton pour ce principal (hypothèse H-n, §9.9). Cela vaut pour
tout identifiant de l'application : le secret que le constat a vu, et tout autre secret,
certificat ou identifiant fédéré que l'attaquant aurait ajouté et que le journal n'a pas encore
montré. C'est sa force : un seul verbe répond à tout identifiant ajouté. **Ce qu'il ne coupe pas** :
un jeton déjà émis vit jusqu'à son expiration, 60 à 90 minutes par défaut (hypothèse 6 du §5).

**Ce qu'il casse à tort.** Tout ce que l'application fait : toutes ses charges et tous ses
utilisateurs s'arrêtent (§2.5). C'est le faux positif le plus cher des verbes réversibles. Dans le
tenant de test, l'application cible ne porte aucune charge : rien ne tombe. Chez un client, une
application de production tomberait jusqu'au retour (§9.11).

**Pourquoi la clé de l'opérateur.** Un verbe lourd s'approuve sur le poste de l'opérateur, le nom
de la cible tapé (décision du Q4, 05/11, §3.2). La forme exacte du geste, conçue par IR1ch (réponse
au Q9.1), est au §9.13. La console dépose une demande ; elle ne la signe
pas pour l'opérateur. Une console compromise (son jeton, sa clé de file) peut donc demander, jamais
approuver : la clé de l'opérateur ne quitte pas le poste. Ce que cette clé ne borne pas : root sur
Imladris, qui tient le certificat d'`identity` (§9.3, « Ce que chaque clé ouvre »).

**Pourquoi l'identifiant fédéré était recommandé**, en une ligne : il était léger, donc un clic sans
clé de l'opérateur et un lot de moins ; mais il ne répondait qu'à un identifiant fédéré, et le
constat du banc est un secret.

**Pourquoi il répond au constat du banc.** Retirer un secret est irréversible (§2.1) : cela reste
une étape de l'humain. Désactiver le principal coupe l'usage de ce secret tout de suite, et se
défait. L'humain retire ensuite le secret, à son rythme.

**Ce que fait le verbe**, dans l'ordre :
1. relire le principal (`GET /servicePrincipals/{id}?$select=id,appId,accountEnabled`) : c'est
   bien celui de l'application de la proposition (le même `appId`). S'il est déjà désactivé :
   `nothing_to_do`, et c'est dit ;
2. garder son état d'avant (`accountEnabled: true`, l'heure, la demande) dans un répertoire
   qu'`identity` est seul à monter ;
3. désactiver : `PATCH /servicePrincipals/{id}` avec `{"accountEnabled": false}` (doc, §2.5) ;
4. relire : `accountEnabled` vaut `false`. Le reçu dit « tenu » ou « pas tenu ».

**Le retour** : `entra_enable_principal`, `{"accountEnabled": true}`, puis relire. Seulement si
`identity` l'a désactivé lui-même, l'a vu actif juste avant (son état gardé), et le trouve encore
désactivé. Il ne réactive jamais ce qui l'était déjà avant lui (§2.5). Le retour est léger : un
clic dans la console (§3.2), sans la clé de l'opérateur.

**La garde du retour est plus simple qu'avec l'identifiant fédéré.** Réactiver ne recrée rien : ni
émetteur, ni sujet, ni secret. Il remet un booléen sur un objet qui existe. La garde `bridge` du
découpage du 01/12, qui empêchait de recréer une fédération vers le tenant réel, n'a plus d'objet.
Reste la règle ci-dessus : on ne réactive que ce qu'on a soi-même désactivé.

**Le retour ne fait pas de carte.** La règle `entra-credential-added-dir-tenant` ne retient que les
lignes qui changent `KeyDescription` ou `FederatedIdentityCredentials`
(`infra/glorfindel-host/client_rules.bench.yaml:315`). Désactiver et réactiver changent
`AccountEnabled` (hypothèse H-k) : aucune carte nouvelle. IR1d lit ces écritures, sous l'identité
d'`identity`, pour les accorder à un reçu (§9.7).

**Ce qui reste une étape de l'humain** : retirer le secret ajouté (irréversible) ; tout constat
qui n'est pas un identifiant ajouté ; toute cible hors du tenant de test. Le plan l'écrit comme
aujourd'hui, avec la commande complète.

**L'ordre, au banc comme chez un client** : couper (le principal désactivé, vérifié), nettoyer (le
secret retiré à la main), remettre (le principal réactivé, vérifié).

### 9.3 Où vit `identity`, et pourquoi là

**Le schéma** : qui tourne où, ce qu'il tient, et ce qui traverse d'un tenant à l'autre.

```
 TENANT RÉEL                                  │  TENANT DE TEST (un compte Microsoft à part)
                                              │
 Imladris, une VM                             │  Entra ID du tenant de test
   watch ── identité managée de la VM         │    application cible : inscrite, vide de droits
          ── certificat du lecteur ══ pont 2, lecture ══►  lecteur de la watch
                                              │              Application.Read.All
   console, bot : aucune clé de ce tenant     │
   eregion-identity                           │
     réseau sans point de jeton               │
     certificat d'identity ════ pont 1, écriture ═══►  identity
                                              │              Application.ReadWrite.OwnedBy,
                                              │              Directory Readers,
                                              │              propriétaire de la cible
                                              │
 Le poste de l'opérateur                      │  Abonnement du tenant de test
   la clé de l'opérateur (jamais Imladris)    │    groupe du workspace d'audit
   la fenêtre A ; la fenêtre B ─ apply ──────────►    ses étiquettes : la moitié d'ARM
                                              │      Log Analytics Reader : identity ;
 Orodruin : rien d'identity, rien du lecteur  │      et la watch, par Lighthouse ◄── délégation
```

**Chaque pièce, où elle tourne, ce qu'elle tient, et pourquoi là** :

| Pièce | Où elle tourne | Ce qu'elle tient | Pourquoi là |
|---|---|---|---|
| `identity`, le processus | un conteneur à part sur Imladris, `eregion-identity`, sous le profil `identity`, sur un réseau Docker coupé du point de jeton (la règle de l'hôte, reposée au démarrage et chaque minute : IR1cj, #1502) ; démarré par son geste, `make imladris-identity-start` ou `deploy.sh` au redéploiement s'il tournait avant, jamais relancé par Docker seul | son certificat du tenant de test ; sa clé de reçus ; son registre des nonces ; l'état gardé pour le retour ; les clés publiques épinglées de la watch, de la console et de l'opérateur | la file vit sur le disque d'Imladris (`runs/`) : il relève là où la console dépose, à toute heure |
| `identity`, l'identité | une application mono-tenant du tenant de test et son principal, déclarés dans `infra/dir-tenant/`, appliqués depuis la fenêtre B, éteints par défaut | `Application.ReadWrite.OwnedBy` ; Directory Readers ; Log Analytics Reader sur le groupe du workspace d'audit ; la propriété de l'application cible | native du tenant où elle agit : son certificat ne vaut que là (H-b) |
| le lecteur de la watch | dans le processus de la watch, sur Imladris ; son application, dans le tenant de test | son certificat ; `Application.Read.All` | la watch écrit le plan et vérifie l'acte (Q9.7) ; Lighthouse ne lui donne pas Graph (H-a) |
| la clé de l'opérateur | le poste de l'opérateur, jamais Imladris | une clé Ed25519, comme celles des services de la file (`eregion_core/action_queue.py:7`) ; sa partie publique épinglée chez `identity` | le geste d'un verbe lourd (décision du Q4, 05/11) |
| la watch, côté tenant réel | Imladris, sous l'identité managée de la VM | Log Analytics Reader sur le groupe du workspace d'audit, par Lighthouse | inchangé depuis le 01/12 |

**Pourquoi pas ailleurs** :
- **Pas Orodruin.** Orodruin est le côté rouge : il héberge les injecteurs, dont celui du tenant de
  test. Il n'existe pas chez un client, où `identity` doit tourner. Aucun canal ne va de la file à
  lui : la file vit sur le disque d'Imladris, et Orodruin ne tire ni n'écoute rien. Son contrat
  refuse enfin tout identifiant du tenant de test hors d'un run d'annuaire
  ([`tenant-test-annuaire.md`](tenant-test-annuaire.md), §4 a).
- **Pas une VM dédiée.** Elle n'existerait qu'au banc : chez un client, il n'y a qu'un tenant, rien
  à séparer. Elle ajouterait un canal entre deux hôtes, à signer et à surveiller, une VM payante, et
  un lot de plus.
- **Pas le poste de l'opérateur.** Il ne tourne que quand le poste est allumé, et la file
  d'Imladris ne lui arrive pas. Le poste ne tient que la clé de l'opérateur.
- **Pas un scénario d'Annatar, pour le déclencheur** (Q9.4). Une technique d'annuaire de la
  bibliothèque crée sa propre application et lui donne un rôle d'annuaire : une identité
  privilégiée, qu'on n'inscrit jamais (Q6 du 05/11), donc jamais une cible. La jouer sur
  l'application cible demanderait de faire de l'injecteur un propriétaire de la cible. Un secret
  ajouté par Jonathan suffit : la règle le voit comme tout ajout.

**Les deux ponts : la décision 1 du 01/12 amendée.** La note du tenant disait qu'« aucune identité
n'a accès aux deux tenants » (décision 1 du 01/12) et qu'il n'y a aucun pont (§7). Ce qui traverse
désormais, sans rien d'implicite :

| Ce qui traverse | Sens | Lecture ou écriture | Ce qu'il permet | Où vit sa clé | Depuis |
|---|---|---|---|---|---|
| la délégation Lighthouse | le tenant de test délègue à l'identité managée d'Imladris | lecture | Log Analytics Reader sur le groupe du workspace d'audit : la watch lit les `AuditLogs` du tenant de test | aucune clé : une délégation d'Azure, pas une identité de l'annuaire | 01/12 (TEN2b) |
| **pont 1** : le certificat d'`identity` | d'Imladris vers le tenant de test | **écriture** | écrire les applications qu'`identity` possède (la cible), en créer d'autres ; lire l'annuaire ; lire le groupe du workspace et ses journaux | sur Imladris, dans un répertoire monté dans le seul conteneur `eregion-identity` (`~/.eregion/identity/`, figé par IR1ci) | déclaré (IR1cc : `identity.tf`, `identity_enabled`, éteint) ; posé à l'apply de la fenêtre B |
| **pont 2** : le certificat du lecteur | d'Imladris vers le tenant de test | **lecture** | lire les applications et les principaux du tenant de test, dont `accountEnabled` | sur Imladris, dans un répertoire monté dans le seul conteneur de la watch (`~/.eregion/dir-reader/`, figé par IR1ci) | déclaré (IR1cc : `watch_reader.tf`, `watch_reader_enabled`, éteint) ; posé à l'apply de la fenêtre B |

Rien ne va dans l'autre sens : aucune identité du tenant de test ne lit ni n'écrit le tenant réel.
Aucune *identité* n'a encore accès aux deux tenants ; un *hôte*, Imladris, tient des identifiants
des deux. Qui tient root sur Imladris tient déjà l'identité de la watch dans le tenant réel ; il y
gagne l'écriture d'une application sans valeur et la lecture d'un annuaire jetable.

**Pourquoi `identity` ne peut jamais émettre de jeton pour le tenant réel.** Quatre verrous, du plus
profond au plus visible :
1. **La frontière de tenant.** Une application mono-tenant n'a de principal que dans son tenant :
   son certificat ne s'échange contre aucun jeton d'un autre (hypothèse H-b). C'est le témoin du
   bornage que la note du tenant demande déjà pour l'injecteur ; il se mesure en IR1e.
2. **Un réseau sans point de jeton.** Sans lui, le point de jeton de la VM lui rendrait un jeton de
   l'identité managée d'Imladris, celle de la watch dans le tenant réel. `identity` refusera de
   démarrer quand ce point lui répond (IR1cf), comme `restore` (`glorfindel/restore_executor.py:132`). Le
   mécanisme est celui de FS1d, écrit une fois : un réseau Docker dont la sortie vers le point de
   jeton est coupée par une règle `DOCKER-USER`, comme le bac à sable d'Orodruin
   (`infra/orodruin/main.tf:272`). IR1ci écrit le réseau et n'y place qu'`identity` ; la règle `DOCKER-USER`, sous le CODEOWNERS,
   vient d'IR1cj (#1502) : `infra/glorfindel-host/cd/notoken.sh`, installé par le CD d'Imladris, lancé
   en root par `eregion-notoken.service` au démarrage de l'hôte puis chaque minute par son timer ; la
   règle remise **en tête** de la chaîne (une règle posée avant elle ne la contourne pas), sa preuve
   écrite dans `/run/eregion-notoken-rules`, à root, lisible sans root. FS1d y placera la console, le bot
   et `restore`, sans rien réécrire. `make imladris-identity-start` (et `deploy.sh`, qui le relance au
   redéploiement) refuse de démarrer `identity` tant que cette preuve manque, a plus de trois minutes ou
   ne porte pas la règle en tête, puis si le point ne se tait pas depuis ce réseau au moment de la sonde ;
   la garde de son entrée (`glorfindel/token_point.py`) refuse de même, quel que soit ce qui le démarre.
   Le geste ne dit ✓ qu'une fois qu'`identity` a écrit sa ligne de départ (son contrat lu et armé), le
   conteneur vivant ; un conteneur qui s'arrête, ou qui se tait 86 secondes (les deux sondes de 3 s de sa
   garde, les 60 s qu'il se donne pour lire son contrat, `READ_BUDGET_S`, et 20 s de marge ; un exécuteur
   muet attend donc 86 s son refus, la borne à mesurer en IR1e), est un refus dit, ses dernières lignes
   montrées, le conteneur retiré (IDS1, #1661).
   La sonde reste un verdict d'un instant (IR1ck) ; la preuve dit que la règle est posée, jamais que rien
   d'autre n'ouvre le chemin ; le contrat de l'exécuteur (IR1cf) ferme le reste.
3. **Aucun autre identifiant monté** : ni session `az`, ni variable `AZURE_*` ou `ARM_*`. Il ne
   prend que son certificat, jamais `DefaultAzureCredential` (IR1b). Des tests du compose le
   figent, sur le modèle de `tests/unit/test_runs_mounts.py` : pas de `network_mode: host`, aucune
   variable `AZURE_*` ni `ARM_*` dans son environnement, sa clé montée chez lui seul.
4. **Deux variables, comparées.** Aujourd'hui, le tenant où agir est `EREGION_TENANT_ID` (§9.1) :
   s'il valait le tenant de test, il ne resterait rien à comparer. IR1cb sépare donc :
   - le **tenant de test**, sa variable à lui (`EREGION_IDENTITY_TENANT_ID`, figé par IR1cb), son
     **abonnement** (`EREGION_IDENTITY_SUBSCRIPTION_ID`), jamais `AZURE_SUBSCRIPTION_ID`, et le groupe
     du workspace d'audit (`EREGION_IDENTITY_RG`) ;
   - le **tenant réel**, sous son nom d'aujourd'hui, `EREGION_TENANT_ID`, qui ne sert qu'à comparer.
   `identity` refuse de démarrer, passif, si l'une des deux est absente ou vide, ou si elles sont
   égales ; et si le `tid` de son jeton n'est pas le tenant de test. Un mutant par refus (égal,
   vide, absent). C'est le miroir du refus de non-égalité de la note du tenant (§4).

**Le lecteur de la watch a les verrous 1 et 4, la moitié du 3, pas le 2.** Il vit dans la watch, à
qui le point de jeton répond, et dont le conteneur porte l'identité de la watch et ses variables
`AZURE_*` : c'est voulu, la watch lit le tenant réel par l'identité managée de la VM. Le verrou 2
(aucun point de jeton) et la moitié « rien d'autre de monté » du verrou 3 ne valent donc pas pour
lui. Il garde la moitié du code : il ne prend que son certificat (`CertificateCredential`,
jamais `DefaultAzureCredential`, ni une variable `AZURE_*`). Il compare ses deux tenants (verrou
4), et ne sert que si son jeton porte le tenant de test et `Application.Read.All` seul (IR1cg). Ce
qu'il risque est borné par son droit : une lecture d'un annuaire jetable.

**Les conditions de TEN2c, reprises sauf une.** Le précédent est le certificat de l'injecteur
d'annuaire (`docs/operations.md`, « Le run d'annuaire ») : posé sur Orodruin le temps d'un run,
hors du répertoire que montent les autres conteneurs, monté en lecture seule dans le seul
détonateur, le point de jeton coupé et prouvé, l'environnement nettoyé, puis retiré. Les deux
certificats d'Imladris reprennent tout cela, **sauf le retrait après usage** : `identity` doit
relever la file à toute heure, et la watch vérifier à toute heure. Ils restent sur Imladris, à
demeure.

**Ce que chaque clé ouvre, si elle est volée** :

| Clé | Ce qu'elle ouvre | Ce qui la borne |
|---|---|---|
| le certificat d'`identity` | dans le tenant de test seul : désactiver et réactiver l'application cible ; lui ajouter un identifiant et agir comme elle (elle ne tient rien) ; créer des applications (`OwnedBy` le permet) | la frontière de tenant (H-b) ; IR1d : toute écriture d'Entra sous son identité sans reçu est une carte critique ; le certificat se sert de partout, l'accès conditionnel qui le bornerait à l'adresse d'Imladris demande une licence payante (H-g) : assumé sur un tenant jetable |
| le certificat du lecteur | lire les applications et les principaux du tenant de test | aucune écriture ; rien dans le tenant réel |
| la clé de l'opérateur | signer l'approbation d'un verbe lourd | seule, rien : il faut aussi une proposition signée par la watch et une demande signée par la console, et `identity` rejoue ses gardes |
| root sur Imladris | les deux certificats, et l'identité de la watch ; **pas** la clé de l'opérateur | **la clé de l'opérateur borne une console compromise, pas root sur Imladris** : avec le certificat d'`identity`, root appelle Graph sans passer par la file. Ce qui reste : IR1d voit l'écriture sans reçu, et le tenant de test ne vaut rien |
| l'injecteur d'annuaire (même tenant) | `RoleManagement.ReadWrite.Directory` : s'attribuer tout rôle d'annuaire, puis ajouter un identifiant à `identity` ou au lecteur, et agir comme eux | le tenant de test seul. Son PKCS#12 n'est sur Orodruin que le temps d'un run (TEN2c), mais il vit aussi sur le poste, dans `~/eregion-secrets/`. Le modèle de menace qu'écrit IR1cf le dit |

**L'inscription, en deux moitiés (Q9.3).** Une application s'inscrit par deux moitiés qui doivent
s'accorder (IDI1, `identity_enrollment`, `eregion_core/inscription.py:566`) :
- **la moitié d'Entra** : les étiquettes de l'application cible ;
- **la moitié d'ARM** : les étiquettes du **groupe du workspace d'audit**, dans l'abonnement du
  tenant de test. Le groupe porte `eregion-target=<banc>` et nomme l'`id` d'objet de l'application
  dans `eregion-identities` (`inscription.py:459`, `:601`).

Pourquoi deux moitiés, ici plus qu'ailleurs : `identity` possède l'application, il peut donc écrire
ses étiquettes. La moitié d'ARM ne tient que s'il ne peut pas écrire celles du groupe. Il n'y tient
que Log Analytics Reader, et IR1cb le vérifie au démarrage (§9.4). Le groupe ne porte toujours que le
workspace : des étiquettes ne sont pas une ressource (note du tenant, §5).

**L'interrupteur (Q9.5).** `identity` a le sien : `EREGION_IDENTITY_QUEUE` (figé par
IR1cd, §9.14), éteint par défaut. Tant qu'il ne vaut pas `1`, `identity` refuse de démarrer et le dit,
comme `restore` avec `EREGION_RESTORE_QUEUE` (`glorfindel/restore_executor.py:126-128`). La
bascule d'`EREGION_ACTION_QUEUE` n'allume donc rien de l'identité. Jonathan l'allume au banc, au
geste 5 (§9.6).

### 9.4 Ce qu'il reprend d'IR1b et d'IDI1b ; les fichiers du 05/11

**Les fichiers du 05/11, et ce qui s'écrit à la place (Q9.6)** :

| Fichier | Ce qu'il crée | Où | Pourquoi ce tenant | Son sort |
|---|---|---|---|---|
| `infra/glorfindel-host/identity_executor.tf` (IR1b, 05/11) | l'application `eregion-glorfindel-identity-executor`, mono-tenant, et son principal ; deux permissions de Graph consenties par attribution (`Application.ReadWrite.OwnedBy`, `User.RevokeSessions.All`) ; la partie publique de son certificat ; Log Analytics Reader sur le workspace du banc | le tenant réel, dans l'état d'Imladris | écrit le 05/11, avant que le tenant de test n'existe : le banc vivait dans le tenant réel, et l'état d'Imladris s'y applique | **gardé éteint** (`identity_executor_enabled = false`), jamais appliqué pour la 1.0. C'est la forme d'un client, qui n'a qu'un tenant : la base de §9.11 |
| `infra/terraform/entra_bench_unit.tf` (IDI1b, 05/11) | des utilisateurs de test ; l'attribut d'inscription sur chacun ; leur appartenance à l'unité administrative restreinte du banc (créée par `make celebrimbor-unit-prepare`) ; trois rôles d'annuaire pour l'exécuteur : User Administrator à la portée de l'unité, Directory Readers, Attribute Assignment Reader | le tenant réel, dans l'état de Celebrimbor | les verbes sur un utilisateur (décision du Q2, 05/11), sur l'unité du banc | **gardé éteint** (`entra_bench_unit_enabled = false`). Aucun verbe sur un utilisateur dans la 1.0, et un administrateur d'unité demande une licence P1 (H-e) |
| `infra/dir-tenant/identity.tf` (IR1cc, écrit le 04/12) | l'application `identity` et son principal ; la partie publique de son certificat ; `Application.ReadWrite.OwnedBy`, consentie par une attribution ; Directory Readers ; Log Analytics Reader sur le groupe du workspace d'audit ; l'application cible et son principal, dont `identity` est le seul propriétaire ; les étiquettes de la cible et du groupe | le tenant de test, depuis la fenêtre B | le tenant où le verbe agit | derrière `identity_enabled`, éteint par défaut ; l'injecteur inchangé, prouvé par `tftest` (drapeaux éteints comme allumés) |
| `infra/dir-tenant/watch_reader.tf` (IR1cc, écrit le 04/12) | l'application du lecteur de la watch et son principal ; la partie publique de son certificat ; `Application.Read.All`, consentie par une attribution | le tenant de test, depuis la fenêtre B | le tenant que la watch doit lire (Q9.7) | derrière `watch_reader_enabled`, éteint par défaut |

Le consentement, dans les deux nouveaux fichiers, est une attribution de rôle d'application de
Graph : elle **est** le consentement d'administrateur (décision 4 du 01/12, note du tenant). Aucun
bouton du portail.

**Ce qu'il reprend, et ce qui tombe** :

| Ce qui | D'où | Dans le tenant de test |
|---|---|---|
| Le contrat lu au démarrage (`identity_contract.start`) | IR1b | **gardé** : le jeton, les droits relus dans Graph, la liste fermée, `beyond_contract`, `contract_unreadable`, le plafond de ce qu'il possède, chaque objet possédé jugé par `privilege_refusal`. **Change** (IR1cb) : le tenant qu'il attend vient de sa variable à lui, comparé au tenant réel (§9.3, verrou 4) ; et il lit ses rôles d'Azure sur le groupe et l'abonnement du tenant de test (ci-dessous, la moitié d'ARM) |
| La liste refusée (`REFUSED_PERMISSIONS`, `REFUSED_ROLES`, `identity_contract.py:97-116`) | IR1b | **gardée** telle quelle. L'injecteur du même tenant tient `RoleManagement.ReadWrite.Directory` : c'est une autre identité, et `identity` ne le tient jamais |
| `VERB_RIGHTS` (`identity_contract.py:122-128`) | IR1b | **gardé** : désactiver et réactiver un principal demandent `Application.ReadWrite.OwnedBy`. Un droit qui manque retire seulement les verbes qui en ont besoin (`Verdict.allows`, `:170-173`) : sans `User.RevokeSessions.All` ni User Administrator, les verbes sur un utilisateur ne sont jamais permis |
| `never_target` | IR1a, IDI1 | **gardé**, avec les identités du tenant de test : `identity`, le lecteur de la watch, l'injecteur, le compte de la fenêtre B, chacun par son `id` d'objet, depuis les sorties du module ; et toujours celles du tenant réel. **Figé par IR1ca** : leur variable, `EREGION_DIR_TENANT_NEVER_TARGET` (`eregion_core/never_target.py`, `of_tenant`), lue par la watch pour le plan d'une carte du tenant de test ; nommée nulle part ou mal écrite, toute identité du tenant de test est refusée |
| L'inscription d'une application, en deux moitiés (`identity_enrollment`, `eregion_core/inscription.py:566`) | IDI1 | **gardée**, les deux moitiés du §9.3 (Q9.3). Le banc : `dir-tenant`, figé par IR1cb, admis dans la seule portée du tenant de test (`IdentityScope.for_test_tenant`), jamais par `_is_known_bench` ; aucune instance de Celebrimbor ne peut le prendre (§9.12) |
| La moitié d'ARM, vérifiée au démarrage | nouveau | **ajoutée** (IR1cb). Le contrat d'IR1b ne lit que Graph : un rôle d'écriture d'Azure sur le groupe ou l'abonnement laisserait `identity` écrire les deux moitiés. IR1cb fait une seule lecture, à la portée du groupe, de ses propres attributions de rôle d'Azure (`$filter=assignedTo('<oid>')`) : celles du groupe, de ses ressources et de l'abonnement au-dessus (hypothèse H-l). `identity` reste passif si elle échoue, ou si elle rend autre chose que Log Analytics Reader sur le groupe |
| La garde d'un utilisateur de test (`user_enrollment`, `inscription.py:688`) | IDI1b | **ne sert pas** : aucun verbe sur un utilisateur |
| L'unité administrative restreinte, le User Administrator borné, l'ensemble d'attributs | IDI1b | **tombent** pour la 1.0. Le tenant de test borne déjà, et un administrateur d'unité demande une licence P1 (H-e) |
| `User.RevokeSessions.All` | IR1b | **tombe** : aucun verbe sur un utilisateur |
| La clé de l'opérateur et la commande du poste (§3.2) | IR1, Q4 du 05/11 | **reprises** : désactiver un principal est un verbe lourd. IR1ch les écrit (§9.7) |
| Le débit (Q3 du 05/11) | IR1 | **gardé** : un verbe par carte, un plafond par heure pour tout le tenant de test ; les chiffres se fixent dans IR1cf |

### 9.5 La chaîne, de la carte au retour

```mermaid
flowchart LR
  A["AuditLogs du tenant de test<br/>un secret ajouté à la cible"]:::data --> W["La watch<br/>règle dir_tenant, par Lighthouse<br/>carte identity_change"]:::blue
  W --> P["Le plan, par le code<br/>lu par le lecteur de la watch<br/>proposition signée par la watch"]:::blue
  P --> H["Un humain clique<br/>dans la console"]:::human
  H --> O["L'opérateur signe<br/>sur son poste, le nom tapé"]:::human
  O --> G["identity, sur Imladris<br/>ses gardes rejouées"]:::guard
  G --> X["Le principal désactivé<br/>relu, reçu signé"]:::blue
  X --> V["La watch vérifie<br/>accountEnabled relu<br/>par le lecteur"]:::blue
  X -. "le retour, sur un clic" .-> R["Le principal réactivé<br/>s'il l'a désactivé lui-même"]:::guard
  classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
  classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
  classDef human fill:#2e9e6a,stroke:#1d6b47,color:#ffffff
  classDef data fill:#e9edf3,stroke:#8a96a8,color:#18212b
```

**Où se passe chaque étape**, d'un tenant à l'autre :

| # | Tenant réel : Imladris, le poste | Tenant de test | Lot |
|---|---|---|---|
| 1 | | Jonathan ajoute un secret à l'application cible, depuis la fenêtre B (Q9.4). Entra ID l'écrit dans ses `AuditLogs`, qui vont au workspace d'audit (~5 min, mesuré le 01/12) | geste |
| 2 | La watch lit le workspace par Lighthouse (règle `entra-credential-added-dir-tenant`) et fait une carte `identity_change`, ancrée, par le code, sans modèle (§1.2) | (lu) | là (TEN3, ID1) |
| 3 | La carte sait son tenant : le backend `dir_tenant` de sa règle (`context.tenant`, puis `identity_plan.tenant`, IR1ca). Le plan est écrit par le code : `entra_disable_principal` sur le principal de la cible, puis l'étape de l'humain « retirer le secret » | Le lecteur de la watch lit l'application et son principal (`Application.Read.All`) | IR1ca, IR1cg |
| 4 | La proposition, signée par la watch (`eregion.action-queue/1`, `kind: proposal`, `plane: identity`) : le tenant de test, le principal par son `id`, le verbe, son poids, la preuve (`CorrelationId`, `EventId`). Jamais sur une cible de `never_target` | | IR1cd |
| 5 | Un humain clique dans la console. Elle dépose une demande signée par sa clé (`eregion.identity-request/1`, `runs/console/identity/`), derrière `EREGION_IDENTITY_QUEUE`. La carte dit « en attente de l'opérateur » et la commande à taper. Le bot montre, n'agit pas | | IR1cd, IR1ce |
| 6 | Sur le poste, l'opérateur lance `make identity-act REQUEST=<id>` (§9.13). Elle lit la demande sur Imladris par le SSH épinglé, la montre, demande le nom de la cible, signe l'empreinte de la demande et le nom tapé avec la clé de l'opérateur, et dépose l'approbation à côté de la demande (`<id>.operator.json`) | | IR1ch |
| 7 | `identity` relève. Il vérifie la demande (FS1, §2.8), la signature de l'opérateur, puis la proposition, avec la clé de la watch épinglée chez lui. Puis ses gardes (§3.3) : le tenant, l'inscription, `never_target`, le débit, le nom tapé égal au nom relu, la preuve relue | Il relit la preuve dans le workspace (son Log Analytics Reader), puis le principal dans Graph | IR1cf |
| 8 | | Il garde l'état d'avant, désactive le principal, le relit (§9.2) | IR1cf |
| 9 | Le reçu, signé par sa clé, dans son répertoire (`runs/identity/`) : le résultat et la relecture. La console le dit sur la carte | | IR1cf, IR1ce |
| 10 | La watch vérifie et passe la carte à « vérifié » | Le lecteur relit `accountEnabled` : `false` | IR1cg |
| 11 | IR1d accorde l'écriture à son reçu. Une écriture d'Entra sous l'identité d'`identity` sans reçu fait une carte critique | La ligne d'`AuditLogs` de l'écriture, lue par Lighthouse | IR1d |
| 12 | | Jonathan retire le secret, à la main, depuis la fenêtre B | geste |
| 13 | Le retour : un clic dans la console, sans la clé de l'opérateur ; la même chaîne avec `entra_enable_principal`, puis la vérification par le lecteur et l'accord d'IR1d | `accountEnabled: true`, relu | IR1ce, IR1cf, IR1cg, IR1d |

**Jamais autonome** : aucun mode ne débloque un verbe d'identité (§3.1). **Jamais la watch** : dans
le tenant de test, elle ne tient que deux lectures, celle de Lighthouse et celle du lecteur.

### 9.6 Les gestes de Jonathan, dans l'ordre

Chacun après le lot qui le prépare (§9.7). Le plan est montré avant tout apply ; aucune valeur réelle
n'entre dans le dépôt. Les commandes exactes vont dans `docs/operations.md` avec leur lot.

0. **Les réponses aux questions du §9.10.** Faites le 02/12.
1. **Sur le poste, tirer la clé de l'opérateur** : `make operator-key` (IR1ch, §9.13). Sa partie
   publique, la ligne `EREGION_OPERATOR_KEY=ed25519:…` qu'elle imprime, va, au geste 5, dans
   l'environnement d'`identity`. Ce que ça ouvre : rien, tant qu'aucune demande n'existe.
2. **Sur Imladris, tirer les deux certificats** (une cible `make`, IR1ci) : celui d'`identity`, et
   celui du lecteur de la watch. **Où elle s'exécute** : sur le poste, depuis la fenêtre A ; elle
   joint Imladris par le SSH épinglé (vérifié avant tout envoi, comme `make orodruin-dir-cert`), y
   tire chaque clé avec `openssl` dans son répertoire, et ne ramène que les parties publiques. Elle
   n'attend donc pas la release : le code d'Imladris n'y sert pas. Chaque clé reste sur Imladris.
   Ce que ça ouvre : rien, aucune application ne les accepte encore.
3. **Fenêtre B, l'apply du module du tenant de test** : les deux drapeaux à `true` dans
   `dir_tenant.auto.tfvars` (`identity_enabled`, `watch_reader_enabled`) ; les deux parties publiques
   restent là où `make imladris-identity-certs` les a écrites, et `make` les y lit (`DIR_IDENTITY_CERT`,
   défaut `~/eregion-secrets/identity.crt` ; `DIR_READER_CERT`, défaut `~/eregion-secrets/dir-reader.crt` ;
   jamais un chemin ni une valeur dans le fichier), avec leur fin. Puis `make dir-tenant-plan`, relu, puis
   `make dir-tenant-apply`. Le plan ne montre aucun changement de l'injecteur (IR1cc le fige). Il
   pose : `identity` et son principal, son certificat, son consentement
   (`Application.ReadWrite.OwnedBy`), Directory Readers, Log Analytics Reader sur le groupe ;
   l'application cible et son principal, dont `identity` est le seul propriétaire, et ses
   étiquettes ; les étiquettes du groupe ; le lecteur de la watch et son principal, son certificat,
   son consentement (`Application.Read.All`). Ce que ça ouvre : l'écriture de la cible et la
   création d'applications par `identity`, la lecture de l'annuaire par le lecteur, dans le tenant
   de test seul.
4. **Publier la release qui porte IR1ca à IR1ci et IR1d**, puis la laisser au CD d'Imladris
   (`infra/glorfindel-host/README.md`, « Le CD d'Imladris »). Ce que ça ouvre : le code d'`identity`,
   du lecteur et du réseau `notoken` sur Imladris, éteint. Le point de jeton n'en est coupé qu'avec la
   règle `DOCKER-USER` d'IR1cj (#1502), dans le CD d'Imladris : `make imladris-cd-install` de nouveau
   après la release qui la porte (le CD n'installe pas ses propres unités) ; sans elle, `make
   imladris-identity-start` refuse de démarrer `identity`.
5. **Sur Imladris, l'environnement** (`host.env`) :
   - pour `identity` : l'identifiant de son application, le tenant de test et son abonnement, le
     tenant réel, le chemin de son certificat, les `id` de `never_target` du tenant de test, le
     groupe du workspace, les clés publiques épinglées (la watch, la console, l'opérateur), et
     `EREGION_IDENTITY_QUEUE=1` ;
   - pour la watch : l'identifiant du lecteur, le chemin de son certificat, le tenant de test, et les `id`
     de `never_target` du tenant de test (`EREGION_DIR_TENANT_NEVER_TARGET`, IR1ca : sans elle, chaque
     étape du plan d'une carte du tenant de test est celle de l'humain) ;
   - puis recréer la watch par ses contrôles (`make imladris-identity-watch`, IR1ck) et démarrer
     `identity` sous son profil (`make imladris-identity-start`, IR1ci).
   Ce que ça ouvre : `identity` démarre, lit son contrat, s'arme ; le geste ne dit ✓ qu'après sa ligne
   de départ (86 s au plus, IDS1), un contrat qui le laisse passif est un refus dit, ses lignes montrées ; la watch lit
   l'annuaire du tenant de test. Rien ne part sans une demande signée et la signature de l'opérateur.
6. **Au banc, IR1e** : ajouter un secret à l'application cible depuis la fenêtre B (Q9.4) ; attendre
   la carte ; cliquer dans la console ; signer sur le poste, le nom tapé ; constater le principal
   désactivé et la carte « vérifié » ; retirer le secret à la main ; réactiver d'un clic ; constater
   le retour vérifié. Puis les témoins : une demande de jeton du tenant réel avec chacun des deux
   certificats, refusée ; une console qui demande sans signature de l'opérateur, refusée
   (`operator_gesture_missing`).

### 9.7 Le découpage

En jours de travail effectif, à ±50 %, comme la ROADMAP. Chaque lot de code demande sa plage de
mutants à l'Orchestre. Les noms suivent la forme d'un lot du manuel (`LOT`, `scripts/manuel.py:78`) :
une ou deux minuscules après le chiffre. **Vérifiés libres** le 02/12 par `git grep` dans
`scripts/mutants/`, `changes/`, `CHANGELOG.md`, `docs/manuel/modules.yaml` et `ROADMAP.md` : IR1ca à
IR1cf n'y sont que proposés (la ROADMAP, ce document, et l'entrée d'IR1c0 dans `CHANGELOG.md`, qui les
nomme en conception) : aucun fragment, aucun mutant, aucune brique ne les prend. IR1cg, IR1ch et IR1ci
n'y sont nulle part.

| Lot | Titre | Ce qu'il fait | Taille | Attend | Session |
|---|---|---|---|---|---|
| **IR1ca** | La carte du tenant de test, et son plan | Une carte d'une règle `dir_tenant` porte son tenant. Son plan ne lit jamais le Graph du tenant réel pour elle (`agent.py:1140`) : il prend le lecteur du tenant de la carte, et tant qu'il n'y en a pas, il marque « pas lu », jamais inventé (`entra_plan.py`). Pour un identifiant ajouté à une application du tenant de test, le verbe d'`identity` est `entra_disable_principal`, son poids « lourd » dit ; retirer l'identifiant reste une étape de l'humain. `never_target` du tenant de test lu. Les noms neutralisés dans `steps_text` (§6). Tests, mutants | 1,5–2 j | rien | Glorfindel |
| **IR1cb** | Le contrat et l'inscription, pour le tenant de test | Les variables séparées du verrou 4 (§9.3) ; le refus si elles sont égales, vides ou absentes, un mutant par refus. Une portée d'inscription pour le tenant de test (`IdentityScope` : le tenant, l'abonnement, le groupe du workspace, le nom du banc). La moitié d'ARM vérifiée au démarrage, une seule lecture (H-l). **Deux réserves** : `EREGION_IDENTITY_EXECUTOR_CLIENT_ID`, que la watch lit aussi pour `never_target` (`eregion_core/never_target.py:50`, `docker-compose.yml:190`), porte désormais l'application du tenant de test : IR1cb dit ce qu'il porte, et si celle du tenant réel garde un nom à elle ; le nom du banc ne doit pas être pris par une instance de Celebrimbor (`infra/terraform/locals.tf:40`). **Tranchées par IR1cb : §9.12.** Faux Graph, faux ARM, tests, mutants | 2 j | rien | Glorfindel |
| **IR1cc** | Les deux applications du tenant de test, en Terraform | Dans `infra/dir-tenant/`, deux fichiers, chacun derrière son drapeau (§9.4) : `identity`, la cible, les étiquettes, les rôles, le consentement ; le lecteur de la watch et son consentement. Les sorties pour `never_target`. `tftest` : éteint, rien ; allumé, ces portées exactement ; l'injecteur inchangé dans tous les cas. `identites.md` (les deux lignes passent de « prévue » à « dépôt »). Coordonné avec l'Orchestre rouge : le module porte l'injecteur (TEN2b) | 2 j | rien | Infra |
| **IR1ci** | La place d'`identity` et du lecteur sur Imladris | Le réseau Docker `notoken`, déclaré pour être coupé du point de jeton, le mécanisme de FS1d écrit une fois (§9.3, verrou 2) ; la coupure elle-même, la règle `DOCKER-USER` de l'hôte, vient d'IR1cj (#1502, sous le CODEOWNERS) ; d'ici là, une sonde et une garde d'entrée refusent de démarrer `identity`. Le service `identity` (conteneur `eregion-identity`) sous son profil, sur ce réseau, durci comme `restore` ; ses montages (`runs/console/identity/` en lecture, `runs/identity/`, son répertoire de clés). Le montage du certificat du lecteur dans la seule watch. Les cibles `make` : tirer les deux certificats, démarrer `identity`. Les tests du compose du verrou 3. `host.env.example`, `docs/operations.md` | 2–3 j | rien | Infra |
| **IR1cj** | La coupure du point de jeton sur Imladris, et `identity` au redéploiement | La règle `DOCKER-USER` de l'hôte (verrou 2, §9.3) : `cd/notoken.sh` et ses unités `systemd`, au démarrage puis chaque minute, sa preuve lisible sans root, lue avant la sonde. `deploy.sh` : `runs/identity`, `~/.eregion/dir-reader` 0700, les contrôles de la watch avant de la recréer, `identity` relancé par son geste s'il tournait. Le fichier d'hôtes épinglé ne tient qu'une clé ; `-F none` pour toute cible vers Imladris | 1–2 j | IR1ci, IR1ck | Infra |
| **IDS1** | Le démarrage d'`identity` jugé par ce qu'il dit | `identity_host.sh start` attendait six secondes puis disait ✓ d'un conteneur encore là : un exécuteur qui refuse après ses deux sondes de 3 s s'arrête vers 6,5 s, et le ✓ mentait (constat de la relecture d'IR1cj). Il attend désormais la ligne de départ de l'exécuteur (son contrat lu et armé), au plus 86 s (un regard, puis un après chaque seconde) ; un arrêt ou un silence est un refus dit, `deploy.sh` le marque « ⚠ ». La borne liée à `token_point.TIMEOUT_S` et à `identity_contract.READ_BUDGET_S` (2 × 3 + 60 + 20 s de marge), la ligne entre les deux fichiers, l'ordre des regards (journaux, puis état), par des tests. Tests, mutants | 0,5 j | IR1cj | Infra |
| **IR1cg** | Le lecteur de l'annuaire à deux tenants | La watch choisit son lecteur de Graph par le tenant de la carte : le tenant réel, l'identité managée, comme aujourd'hui ; le tenant de test, le certificat du lecteur (`CertificateCredential`, jamais `DefaultAzureCredential`). Ses variables, ses deux tenants comparés ; il ne sert que si son jeton porte le tenant de test et `Application.Read.All` seul, sinon « illisible », avec pourquoi. Le plan (IR1ca) et Verify (`identity_checks.py`) le prennent. La vérification de l'acte : `accountEnabled` relu, la carte « vérifié » ou « pas tenu ». Graph seulement dans `glorfindel/providers/azure/` (`test_provider_boundary.py`). Faux Graph, tests, mutants | 2 j | rien (IR1ca fusionne d'abord) | Glorfindel |
| **IR1ch** | La clé de l'opérateur, et la commande du poste | **Conçoit la forme du geste** (réponse au Q9.1), en partant de celle du §3.2, proposée ici. La clé Ed25519 de l'opérateur, tirée sur le poste, jamais sur Imladris ; sa partie publique épinglée chez `identity` (`EREGION_OPERATOR_KEY`, figé au §9.13). La commande du poste (`make identity-act`, le nom du §3.2, figé au §9.13) : la demande lue sur Imladris par le SSH épinglé, montrée, le nom de la cible tapé, la signature sous un domaine à elle (`eregion.identity-operator/1`), déposée à côté de la demande. La vérification, dans `eregion_core/` : la signature, la clé épinglée, la demande nommée par son empreinte, la fraîcheur, le nonce. Utilisable depuis le téléphone, par le poste (MOB1). Tests, mutants | 2–3 j | rien | Glorfindel |
| **IR1cd** | La file d'identité et la proposition | `eregion_core/identity_queue.py`, sur le modèle de `restore_queue.py` : le domaine, le répertoire, la vérification, le registre des nonces. La proposition signée par la watch sur la carte, avec le poids du verbe. L'interrupteur (Q9.5). Le bot refuse toute demande d'identité. Tests, mutants | 2 j | IR1ca | Glorfindel |
| **IR1ce** | La console : la demande, l'attente de l'opérateur, le reçu, le retour | Un clic sur la proposition dépose la demande. La carte dit l'état, lu dans les reçus et les signatures : demandée, en attente de l'opérateur (avec la commande exacte à taper), refusée et pourquoi, faite, vérifiée. Le bouton du retour, un clic. Discord montre, n'agit pas. Rien du dehors écrit brut (#254) | 1,5–2 j | IR1cd, IR1ch | Console |
| **IR1cf** | `identity` et son premier verbe | `glorfindel/identity_executor.py`, sur le modèle de `restore_executor.py` : le refus de démarrer (l'interrupteur, les deux tenants, le point de jeton), le contrat, la demande, la signature de l'opérateur, la proposition, les gardes (§3.3, et le nom tapé relu), l'état gardé, la désactivation, la relecture, le reçu signé, le retour et sa règle (§9.2), les cartes critiques. `modele-de-menace.md` : les deux ponts, l'injecteur qui peut prendre `identity`, root sur Imladris (§9.3). Tests, mutants | 3–4 j | IR1cb, IR1cd, IR1ch | Glorfindel |
| **IR1d** | `identity` surveillé | Une règle sur le backend `dir_tenant` lit les écritures d'Entra sous l'identité d'`identity`. Accordée à un reçu (la désactivation comme la réactivation) : rien de plus. Sans reçu : une carte critique, décidée par le code. Fait (#1651) : §9.17 | 2–3 j | IR1cf | Glorfindel |
| **IR1e** | Au banc | Les gestes du §9.6 ; puis le constat, le plan, la demande, la signature, l'exécution, la vérification et le retour, chacun mesuré ; les témoins du bornage ; les hypothèses du §9.9 | gestes | tout ce qui précède | Jonathan, Tests |

**En tout** : 20 à 25 jours de sessions, dont 14,5 à 18 de la session Glorfindel, 4 à 5 d'Infra, 1,5
à 2 de Console ; puis les gestes et IR1e.

**Ce que la session Infra touche, et avec qui.** `infra/dir-tenant/` porte aussi l'injecteur, rouge
(TEN2b). IR1cc est fait par la session Infra, coordonné avec l'Orchestre rouge, qui tient le rouge :
ses ressources vont dans des fichiers à part, derrière leurs drapeaux, et son `tftest` prouve que
l'injecteur ne bouge pas.

**L'ordre de fusion** :
1. peuvent partir en parallèle, dès le lancement : IR1ca, IR1cb, IR1cc, IR1ci, IR1ch. Aucun ne lit l'autre ; deux voies de la session Glorfindel les prennent dans l'ordre du §9.8 (IR1ch après IR1cb). IR1cg
   aussi, mais il fusionne après IR1ca : les deux touchent le chemin du plan (`agent.py`) ;
2. IR1cd, après IR1ca ;
3. IR1cf, après IR1cb, IR1cd et IR1ch ; IR1ce, après IR1cd et IR1ch, à côté d'IR1cf. Le bouton
   fusionne après IR1cf : sans `identity`, une demande ne serait jamais prise ;
4. IR1d, après IR1cf ;
5. la release, les gestes de Jonathan (§9.6), puis IR1e.

### 9.8 Le calendrier, sans ligne de coupe

**La règle (Q9.8, décision de direction du 02/12)** : « les releases sortent quand elles sont
prêtes ». La 1.0 sort avant le 31/12 si elle est prête, en janvier sinon, avec le bon niveau de
maturité et de démontrabilité. Rien ne sort de la 1.0 pour tenir une date : le verbe y entre
complet, IR1d compris.

**Le chemin critique**, en jours de la session Glorfindel, deux lots à la fois (le régime d'elrond),
sans les tours de relecture :

| Voie | Lots, dans l'ordre | Jours |
|---|---|---|
| la voie critique | IR1ca, puis IR1cd, puis IR1cf, puis IR1d | 8,5 à 11 |
| la voie d'à côté | IR1cb, puis IR1ch, puis IR1cg | 6 à 7 |
| ce qui l'allonge | IR1cf attend aussi IR1cb et IR1ch : au plus un jour d'attente | 0 à 1 |
| **en tout** | | **9 à 12** |

Infra (IR1cc, IR1ci : 4 à 5 jours) et Console (IR1ce : 1,5 à 2 jours) courent à côté, hors du
chemin. Un tour de relecture coûte environ une demi-journée par lot ; sur les quatre lots du chemin,
deux jours de plus au pire. Une seule session Glorfindel, un lot à la fois : 14,5 à 18 jours.

**Ce qui attend Jonathan, et quand** (J0 : le jour du lancement des lots, après la fusion de ce
document ; J+n : n jours ouvrés plus tard ; la session Glorfindel tient deux voies, IR1ca puis IR1cd d'un côté, IR1cb puis IR1ch de
l'autre ; Infra, IR1cc et IR1ci côte à côte) :

| Ce qui | Quand, au plus tôt | Ce qui l'attend |
|---|---|---|
| la clé de l'opérateur, tirée sur le poste (geste 1) | IR1ch fusionné, vers J+4 à J+5 | le geste 5 |
| les deux certificats, tirés sur Imladris (geste 2) : la cible tourne sur le poste et joint Imladris par le SSH épinglé, sans attendre la release | IR1ci fusionné, vers J+2 à J+3 | l'apply |
| l'apply de la fenêtre B (geste 3) | IR1cc fusionné et le geste 2 fait, vers J+3 | le démarrage d'`identity` |
| la release, publiée (geste 4) | IR1d et IR1ce fusionnés, vers J+9 à J+12 | le geste 5 |
| l'environnement d'Imladris et le démarrage (geste 5) | la release déployée par le CD | IR1e |
| IR1e au banc (geste 6) | le geste 5 fait | la preuve de la 1.0 |

**Ce que cela donne en dates, sans rien promettre.** Si les lots partent le 03/12, le chemin finit
entre le 15/12 et le 18/12 sans les tours de relecture, vers le 22/12 avec. Restent la release, les
gestes 4 et 5, puis IR1e. Une 1.0 avant le 31/12 reste possible si rien ne glisse. Sinon, elle
attend le verbe, en janvier ; rien n'en est retiré.

### 9.9 Ce qui est Microsoft : les hypothèses, et les licences

Aucune n'est mesurée ici, sauf quand la ligne le dit. La colonne « Licence » dit ce qui demanderait
une licence payante : le tenant de test tourne sans. **Rien n'est affirmé sans mesure** : chacune se
mesure au banc, en IR1e, avant d'être écrite comme un fait.

| | L'hypothèse | Source | Licence | Ce qu'elle change |
|---|---|---|---|---|
| H-a | Lighthouse délègue des rôles d'Azure sur un abonnement ou un groupe ; rien d'Entra ID ni de Graph | doc, « Tenants, users, and roles in Azure Lighthouse scenarios » | aucune (Lighthouse est gratuit, note du tenant §5) | la watch n'a pas de Graph dans le tenant de test par Lighthouse : d'où le lecteur (Q9.7, IR1cg) |
| H-b | Le certificat d'une application mono-tenant ne s'échange contre aucun jeton d'un autre tenant | doc, « Single-tenant and multitenant apps » | aucune | le premier verrou du §9.3, pour `identity` comme pour le lecteur ; les témoins d'IR1e |
| H-c | `Application.ReadWrite.OwnedBy` permet le `PATCH` d'`accountEnabled` sur le principal d'une application dont `identity` est propriétaire, et donne un 403 sur un autre ; reste à savoir si la propriété de l'application suffit, ou s'il faut aussi celle du principal (hypothèse 2 du §5) | doc, « Update servicePrincipal » (§8) et la référence des permissions ; §2.5 | aucune | le verbe lui-même ; IR1cc fait d'`identity` le propriétaire de l'application **et** de son principal, pour ne pas dépendre de la réponse |
| H-d | Log Analytics Reader porte `*/read` : posé sur le groupe, il en lit les étiquettes | doc, « Azure built-in roles for Monitor » | aucune | la moitié d'ARM de l'inscription (§9.3, Q9.3) |
| H-e | Un administrateur d'unité administrative demande une licence P1, unité restreinte comprise | doc, « Administrative units » (§3.6, hypothèse 14), « Restricted management administrative units » | **P1**, par administrateur | les verbes sur un utilisateur sortent de la 1.0 |
| H-f | Les attributs de sécurité personnalisés : la doc lue le 05/11 les dit gratuits (§3.6) ; la fiche d'IR1c0 les croyait soumis à P1 | doc, « Custom security attributes » | **à vérifier** | sans objet pour la 1.0 : le verbe n'en lit aucun |
| H-g | L'accès conditionnel des identités de charge de travail borne un principal à des adresses | doc, « Conditional Access for workload identities » | **Workload ID Premium** | les deux certificats se servent de partout (§9.3), assumé sur le tenant de test ; chez un client, à proposer (§9.11) |
| H-h | L'export des journaux de connexion vers Log Analytics demande P1 ou P2 ; celui des `AuditLogs`, non | doc, « Integrate Microsoft Entra logs with Azure Monitor logs » ; les `AuditLogs` arrivent sans licence (**mesuré** le 01/12, ~5 min) | **P1 ou P2** pour les connexions | on ne voit pas, dans le tenant de test, les connexions refusées après la désactivation ; la vérification lit `accountEnabled` |
| H-i | Sans licence PIM, `roleEligibilityScheduleInstances` répond `400` `AadPremiumLicenseRequired`, lu « aucun » (IDI1p) | **mesuré** le 06/11 sur le tenant réel ; à remesurer sur le tenant de test | aucune (la réponse sans licence est prévue) | le contrat s'arme sans licence PIM |
| H-j | Un secret ajouté s'écrit dans `AuditLogs` avec la propriété `KeyDescription`, et la règle le voit | **mesuré** le 01/12 (ID1) : une carte en 2 minutes environ | aucune | le déclencheur du banc (Q9.4) |
| H-k | Désactiver et réactiver un principal s'écrivent dans `AuditLogs` (« Update service principal », la propriété `AccountEnabled`), sous l'identité d'`identity`, sans `KeyDescription` | l'hypothèse 9 du §5 ; doc, « Microsoft Entra audit log activity reference » | aucune | le retour ne fait pas de carte (§9.2) ; IR1d lit ces lignes |
| H-l | Log Analytics Reader, posé sur le groupe, lit ses propres attributions de rôle d'Azure (`Microsoft.Authorization/roleAssignments/read`, dans `*/read`) : lues depuis la portée du groupe, avec `$filter=assignedTo('<oid>')`, celles du groupe, de ses ressources et de l'abonnement au-dessus | doc, « Azure built-in roles for Monitor » | aucune | la moitié d'ARM vérifiée au démarrage (§9.4) : une seule lecture ; si elle échoue, `identity` reste passif |
| H-m | `Application.Read.All`, en application, suffit pour lire une application, son principal, `accountEnabled` et ses identifiants (sans leur valeur), et ne permet aucune écriture | doc, « Get servicePrincipal », « Get application », et la référence des permissions | aucune | le lecteur de la watch (IR1cg) : le plan et la vérification |
| H-n | Un principal désactivé n'obtient plus de jeton, quel que soit son identifiant ; un jeton déjà émis vit jusqu'à son expiration ; modifier un principal peut faire relire des propriétés depuis l'application (« updating a service principal may prompt the directory to refresh properties from the app registration », §2.5) | doc, « Update servicePrincipal » ; l'hypothèse 6 du §5 | aucune | ce que le verbe coupe, et quand (§9.2) ; la relecture d'`identity` voit une propriété rafraîchie |

**Les licences, en une ligne** : le verbe, le lecteur, la délégation et les `AuditLogs` ne demandent
aucune licence payante (H-c, H-m, H-a, H-h) ; ce qui en demanderait est hors de la 1.0 (les verbes
sur un utilisateur, P1 ; les journaux de connexion, P1 ou P2) ou assumé (l'accès conditionnel des
certificats, Workload ID Premium).

Les pages, pour la relecture d'IR1e (non relues pour ce lot) :
- « Tenants, users, and roles in Azure Lighthouse scenarios » — https://learn.microsoft.com/en-us/azure/lighthouse/concepts/tenants-users-roles
- « Single-tenant and multitenant apps » — https://learn.microsoft.com/en-us/entra/identity-platform/single-and-multi-tenant-apps
- « Update servicePrincipal » — https://learn.microsoft.com/en-us/graph/api/serviceprincipal-update?view=graph-rest-1.0
- « Get servicePrincipal » — https://learn.microsoft.com/en-us/graph/api/serviceprincipal-get?view=graph-rest-1.0
- « Get application » — https://learn.microsoft.com/en-us/graph/api/application-get?view=graph-rest-1.0
- « Microsoft Graph permissions reference » — https://learn.microsoft.com/en-us/graph/permissions-reference
- « Azure built-in roles for Monitor » — https://learn.microsoft.com/en-us/azure/role-based-access-control/built-in-roles/monitor
- « Conditional Access for workload identities » — https://learn.microsoft.com/en-us/entra/identity/conditional-access/workload-identity
- « Integrate Microsoft Entra logs with Azure Monitor logs » — https://learn.microsoft.com/en-us/entra/identity/monitoring-health/howto-integrate-activity-logs-with-azure-monitor-logs
- « Microsoft Entra audit log activity reference » — https://learn.microsoft.com/en-us/entra/identity/monitoring-health/reference-audit-activities
- les unités administratives et les attributs de sécurité : le §8.

### 9.10 Les réponses de Jonathan (02/12)

Les huit questions du découpage du 01/12, et le nom. Le récapitulatif de Jonathan est sur #547.

| Question | La réponse | Ce qu'elle change |
|---|---|---|
| Le nom | `identity` : le service et le conteneur `eregion-identity`, « l'exécuteur d'identité » dans la prose, sur le modèle de `restore`. Un exécuteur par pouvoir | les noms de ce document, du compose et des cibles `make` |
| Q9.1, le verbe | **désactiver le principal, puis le réactiver** — et non l'identifiant fédéré recommandé. Un verbe lourd : la clé de l'opérateur et une commande, ou un geste, à concevoir | le §9.2 ; un lot de plus, IR1ch, qui conçoit le geste (la forme du §3.2 y est proposée) ; la console dit l'attente de l'opérateur (IR1ce) ; la garde `bridge` du retour tombe |
| Q9.2, l'hôte | **un conteneur à part sur Imladris**, permanent, coupé du point de jeton (recommandé) | la décision 1 du 01/12 amendée : Imladris tient une clé du tenant de test, enfermée dans ce conteneur (§9.3) ; ni Orodruin, ni une VM dédiée |
| Q9.3, la moitié d'ARM | **les étiquettes du groupe du workspace d'audit**, lues par `identity`, ses rôles d'Azure vérifiés au démarrage (recommandé) | IR1cb ; aucun groupe de plus |
| Q9.4, le déclencheur au banc | **un geste de Jonathan** : un secret ajouté à l'application cible depuis la fenêtre B, retiré à la main après (recommandé). Pas un scénario d'Annatar | le geste 6 (§9.6) ; aucun droit de plus pour l'injecteur |
| Q9.5, l'interrupteur | **un interrupteur à `identity`, éteint par défaut** (recommandé) | `EREGION_IDENTITY_QUEUE` (IR1cd) ; la bascule de la file d'actions n'allume rien de l'identité |
| Q9.6, les fichiers du 05/11 | **gardés éteints**, jamais appliqués pour la 1.0, base pour un client ; l'équivalent s'écrit dans `infra/dir-tenant/` (recommandé) | le tableau du §9.4 ; IR1cc |
| Q9.7, la vérification au banc | **la watch lit l'annuaire du tenant de test** (option 2) — et non le reçu suivi du journal recommandé. Une application « lecteur de la watch » (`Application.Read.All`), sa clé sur Imladris, un lecteur de l'annuaire à deux tenants | un second pont, en lecture (§9.3) ; un lot de plus, IR1cg, et un fichier de plus dans IR1cc ; en échange, la vérification est celle d'un client, prouvée dès le banc, et le plan d'une carte de test lit vraiment Graph |
| Q9.8, la ligne de coupe | **aucune**. « Les releases sortent quand elles sont prêtes » : la 1.0 avant le 31/12 si elle est prête, en janvier sinon. Le verbe entre complet, IR1d compris | le §9.8 ; la ROADMAP |

**Ce que tient la liste du tenant de test (IR1ca, relecture du 02/12).** `never_target` nomme une
identité par l'`id` d'objet de son application, son client id ou l'`id` d'objet de son principal.
`EREGION_DIR_TENANT_NEVER_TARGET` tient donc, pour `identity`, le lecteur de la watch et l'injecteur,
**les trois** ; pour le compte de la fenêtre B, son `id` d'objet. Le plan ne laisse une désactivation
à l'exécuteur que si les trois sont lus pour la cible et qu'aucun n'est listé ; un seul non lu, c'est
une étape de l'humain, sa raison dite. Et, sur le tenant de test, l'exécuteur n'a que les verbes d'un
principal (`entra_disable_principal`, `entra_enable_principal`).

### 9.11 Chez un client

Le banc a deux tenants ; un client n'en a qu'un. Ce qui change :

- **Un seul tenant, donc aucun pont.** `identity` est une application native du tenant du client,
  là où vivent ses applications. La watch lit Graph de ce même tenant avec sa propre identité, et
  ses lectures d'IR1a (`Application.Read.All` en est une, §3.4) : le lecteur de la watch n'existe
  pas, le lecteur à deux tenants d'IR1cg se réduit au lecteur par défaut. Rien ne traverse.
- **`identity` est livré éteint.** Son interrupteur est éteint par défaut (Q9.5), son application
  n'existe pas tant que l'administrateur ne l'a pas posée. La base de son Terraform est
  `infra/glorfindel-host/identity_executor.tf`, gardé pour cela (Q9.6). *Proposé, après la 1.0* :
  l'adapter à ce que le verbe demande, en retirant `User.RevokeSessions.All` et en ajoutant
  Directory Readers, que ce fichier ne pose pas (il est aujourd'hui dans
  `infra/terraform/entra_bench_unit.tf`) ; Log Analytics Reader y est déjà.
- **Le consentement d'un administrateur.** Un administrateur du client attribue
  `Application.ReadWrite.OwnedBy` à `identity` : cette attribution est le consentement. Sans elle,
  le contrat ne s'arme pas, et rien ne part.
- **Le choix des applications.** Le client choisit les applications qu'il confie : il les inscrit
  (les étiquettes de l'application et de son groupe, les deux moitiés) et fait d'`identity` leur
  propriétaire. Jamais `identity` lui-même : il ne s'inscrit rien et ne se donne la propriété de
  rien. L'inscription refuse toute identité qui tient un rôle privilégié ou une permission de Graph
  en écriture (Q6 du 05/11).
- **L'interrupteur, dans la console.** Pour la 1.0, c'est une variable de l'hôte
  (`EREGION_IDENTITY_QUEUE`), et aucun lot ne l'affiche dans la console. *Proposé, après la 1.0* :
  la console montre l'état de l'interrupteur et des applications confiées ; l'allumer relâche une
  garde, c'est donc un geste que l'on confirme, comme tout relâchement de la configuration (CFG1,
  [`configuration-console.md`](configuration-console.md)).
- **Un clic, plus la clé de l'opérateur.** Désactiver une application du client : un clic dans la
  console, puis le geste de l'opérateur qu'a conçu IR1ch (§9.13 : sa signature sur son poste, le
  nom tapé). La réactiver : un clic.
  Une application de production tombe jusqu'au retour (§9.2) : c'est pourquoi le verbe est lourd.
- **Ce que la permission permet de plus que le verbe.** `Application.ReadWrite.OwnedBy` permet, sur
  chaque application qu'`identity` possède, d'ajouter ou de retirer un identifiant, de changer sa
  configuration, et de créer de nouvelles applications. Chez un client, ce sont des applications
  réelles : un certificat d'`identity` volé peut ajouter un secret à l'une d'elles et agir comme
  elle, ou les désactiver toutes.
- **Ce qui le borne.** La liste fermée des droits, relue au démarrage : un droit de plus, et
  `identity` reste passif (`beyond_contract`). Ce qu'il possède : des applications inscrites, sans
  privilège, au plus 20 objets, chacun jugé par `privilege_refusal` au démarrage. Le code : un seul verbe,
  sur une demande signée, l'opérateur l'ayant signée, la watch l'ayant proposée. La surveillance
  (IR1d) : toute écriture d'Entra sous l'identité d'`identity` sans reçu est une carte critique.
  Et, si le client a la licence, l'accès conditionnel des identités de charge de travail, qui
  borne le certificat à l'adresse de son hôte (H-g).

### 9.12 Ce qu'IR1cb a tranché (#1492, 02/12)

Les deux réserves de la ligne IR1cb (§9.7), et les noms qu'il fige. Aucune n'est un choix de produit :
ce sont des noms et des frontières de configuration, tranchés dans le lot.

**Les noms figés.** Le tenant où `identity` agit : `EREGION_IDENTITY_TENANT_ID`. Le tenant réel :
`EREGION_TENANT_ID`, son nom d'aujourd'hui, qui ne sert qu'à comparer. L'abonnement du tenant de test :
`EREGION_IDENTITY_SUBSCRIPTION_ID`. Le groupe du workspace d'audit : `EREGION_IDENTITY_RG` (son nom, le
dernier segment de la sortie `dir_tenant_workspace_rg_id` ; jamais un nom qui finit par un point, ni qui
commence par autre chose qu'une lettre, un chiffre ou `_` : ni `.`, ni `..`, ni `(..)`). Son abonnement
n'est jamais celui d'`AZURE_SUBSCRIPTION_ID`. Une seule lecture, dans le cœur partagé
(`eregion_core/identity_tenant.py`), que le contrat et la portée d'inscription prennent tous deux. Chaque
variable absente, vide ou mal écrite, ou les deux tenants égaux : `identity` reste passif, et la raison
nomme la variable. Jamais de valeur par défaut, jamais le repli sur une autre variable.

**Première réserve : ce que porte `EREGION_IDENTITY_EXECUTOR_CLIENT_ID`.**
- *Ce qu'on sait.* La variable sert deux lecteurs : le contrat d'`identity` (son application, le `appid`
  attendu dans son jeton, `identity_contract.py`) et la watch, qui la lit pour `never_target`
  (`eregion_core/never_target.py:50`, `docker-compose.yml:190`). L'application du tenant réel
  (`infra/glorfindel-host/identity_executor.tf`) reste éteinte et n'est jamais appliquée pour la 1.0
  (Q9.6). Un hôte n'a qu'un `identity` : un exécuteur par pouvoir.
- *Tranché.* **Elle porte l'application d'`identity` dans le tenant où il agit** : celle du tenant de
  test au banc (la sortie `dir_tenant_identity_client_id` d'`infra/dir-tenant`, IR1cc), celle du tenant du client chez un
  client (§9.11), où il n'y a qu'un tenant. **L'application du tenant réel ne garde pas de nom à elle.**
  Pourquoi : elle n'existe pas pour la 1.0 ; chez un client, c'est la même variable qui la nomme ; deux
  noms demanderaient à la watch de lire deux variables pour `never_target`, et à `host_env.py` de dire
  laquelle est vide à bon droit, pour une identité qui n'existe pas. Dans la liste de la watch, l'`id` du
  tenant de test se mêle à ceux du tenant réel sans risque : un `id` d'objet est unique, il ne couvre rien
  d'autre ; et c'est ce qu'IR1ca attend, `identity` étant l'une des identités du tenant de test que
  `never_target` doit protéger.
- *Ce qui suit.* La source de la variable, dans `host_env.py` et `host.env.example`, devient la sortie
  d'`infra/dir-tenant` (IR1cc la nomme `dir_tenant_identity_client_id`, IR1ci l'écrit) ; la ligne
  `env:EREGION_IDENTITY_EXECUTOR_CLIENT_ID` d'[`identites.md`](identites.md) nourrit aussi
  `dir-tenant-identity`, passée à « dépôt » par IR1cc.

**Seconde réserve : un nom de banc qu'aucune instance de Celebrimbor ne prend.**
- *Ce qu'on sait.* Celebrimbor étiquette `eregion-target=celebrimbor`, ou `celebrimbor-<espace de
  travail>` pour une instance nommée (`infra/terraform/locals.tf:40`) ; le nom d'un espace de travail de
  Terraform est libre. Tout nom en `celebrimbor-…` peut donc être pris par une instance. Et
  `_is_known_bench` (dans `eregion_core/inscription.py`) admet tout `celebrimbor-…` : c'est aussi la garde
  de la portée d'une VM (`Scope.check`).
- *Tranché.* **Le banc du tenant de test s'appelle `dir-tenant`**, le nom de son module
  (`infra/dir-tenant/`). Il est hors de l'espace des noms de Celebrimbor : aucune instance ne peut
  l'écrire. **`_is_known_bench` ne l'admet pas, et `enrollment` le refuse elle-même** : aucune VM ne s'inscrit jamais sous ce nom. Il n'est
  admis que dans la portée du tenant de test (`IdentityScope.for_test_tenant`), qui nomme le tenant réel
  à part : `EREGION_BENCH=dir-tenant` dans une portée du tenant réel est refusé. Le groupe lu par
  l'inscription est alors celui que sa variable épingle, sans motif `rg-celebrimbor…` et sans défaut ;
  pour un banc de Celebrimbor, le motif reste.
- *Ce qui suit.* IR1cc pose `eregion-target=dir-tenant` et `eregion-zone=bench` sur l'application cible
  et sur le groupe, et l'`id` d'objet de la cible dans `eregion-identities` du groupe — avec
  `identity_enabled` seul (`infra/dir-tenant/identity.tf`, `local.identity_group_tags`).

**La moitié d'ARM, au démarrage** (Q9.3, H-l). Une seule lecture, à la portée du groupe, de ses propres
attributions de rôle d'Azure (`identity_arm.py`) ; Log Analytics Reader sur le groupe, et rien d'autre
parmi ce que cette lecture voit (le groupe, ses ressources, l'abonnement au-dessus) : un rôle sur un autre
groupe de l'abonnement n'y paraît pas, et n'ouvre pas les étiquettes de celui-ci.
Un autre rôle, la même lecture à une autre portée (l'abonnement, une ressource du groupe), une attribution
à un autre principal : `beyond_contract`. Une lecture qui échoue, ou qui ne rend rien (elle repose sur Log
Analytics Reader) : `contract_unreadable`. L'`id` du rôle est celui de la définition intégrée
d'Azure (`73c42c96-…`), lu dans la doc de Microsoft : à relire en IR1e.

**Ce que le lot ne règle pas : chez un client.** Le verrou 4 refuse deux tenants égaux. Chez un client,
il n'y a qu'un tenant (§9.11) : `identity` y agit dans le tenant de la watch. Le refus d'égalité vaut
pour le banc ; chez un client, sa forme est à revoir avec le reste du §9.11, après la 1.0.

Les tests : `tests/unit/test_identity_tenant.py` (faux Graph, faux ARM) ; les mutants M9080–M9091 et M9114–M9119
(`scripts/mutants/IR1cb.py`).

### 9.13 Le geste de l'opérateur : ce qu'IR1ch a retenu (#1503, 02/12)

Jonathan a laissé la forme du geste à concevoir dans son lot (Q9.1). IR1ch part de celle du §3.2 (décision
du Q4, 05/11) et la précise ; il code la clé, la vérification et la commande du poste. Un point était un
choix de produit, la garde de la clé sur le poste : **la Q9.9, tranchée par Jonathan le 02/12 — la clé est
chiffrée par une phrase de passe** (ci-dessous).

**La forme retenue**, en trois temps :
1. **Un humain clique dans la console.** Elle dépose la demande signée par sa clé (IR1cd),
   `runs/console/identity/<id>.json`. La carte dit « en attente de l'opérateur », et la commande exacte à
   taper : `make identity-act REQUEST=<id>` (IR1ce).
2. **L'opérateur la tape sur son poste**, au clavier, ou depuis son téléphone par le terminal du poste
   (MOB1, [`docs/demarrer/mobile.md`](../demarrer/mobile.md)) : la clé ne quitte jamais le poste. La
   commande (`scripts/identity_act.py`), dans l'ordre, chaque étape arrêtant la suivante :
   - elle refuse dans une session d'agent (`EREGION_AGENT_SESSION`, le worktree d'un lot), sur Imladris
     (la marque de son déploiement dans le home courant ou dans un home de `/home`), et sans terminal : un
     nom « tapé » par un tube n'est pas un nom tapé ;
   - elle vérifie que la clé de l'opérateur est là, sans jamais en tirer une : une clé tirée là signerait
     pour aucune épingle ;
   - elle lit la demande sur Imladris par **le SSH épinglé seul** : la forme d'IR1ci (`ssh -F none`, le
     `known_hosts` dédié vérifié par `HOST_SSH_FINGERPRINT`, aucun fichier d'hôtes global,
     `UpdateHostKeys=no`, aucune connexion partagée), ses options relues par `ssh_opts.sh check` puis par
     la commande elle-même (`ssh_refusal` : un `known_hosts` qui n'est pas un fichier non vide, `/dev/null`
     compris, est refusé). Sur Imladris, `scripts/identity_remote.py` (envoyé entier, la bibliothèque
     standard seule) ouvre chaque répertoire du chemin qu'`identity` lit (résolu par Compose depuis IR1cl,
     ci-dessous) depuis le précédent, sans
     jamais suivre un lien, chacun de l'utilisateur, puis la demande depuis ce descripteur : un fichier
     ordinaire, jamais un lien ni une FIFO (aucune attente), au plus 16 Kio (au-delà, refusée), ses octets
     tels quels ; elle la lit en JSON strict (UTF-8, aucun champ deux fois, ni `NaN`, ni `Infinity`, ni un
     nombre que Python lirait infini, `1e400`) ;
   - elle la montre **en JSON**, avec son empreinte : les clés triées, indentées, chaque nom et chaque
     valeur en entier, **tout caractère hors d'ASCII écrit `\uXXXX`**, et un avertissement s'il y en a.
     Deux demandes différentes ne se montrent jamais pareil : un champ imbriqué et une clé qui porte un
     point, une chaîne `"[]"` et un tableau vide, un objet vide, un échappement et son texte, un nom qui
     ressemble à un autre (un `а` cyrillique) s'écrivent chacun à part ;
   - puis le nom de la cible, tapé, pris **tel quel** (un blanc à un bout le fait refuser, jamais rogné
     dans le nom signé), puis **les 8 premiers caractères de l'object id du principal, lus sur la carte
     Discord** que la watch envoie (IR1cm, ci-dessous : exactement 8 parmi `0-9`, `a-f`, majuscules
     acceptées, signés en minuscules ; sinon rien n'est signé), puis « [y/N] » ;
   - elle demande **la phrase de passe** de la clé, sur le terminal et **sans écho** : si le terminal ne
     peut pas la cacher, `getpass` avertirait puis la lirait en clair — l'avertissement est un refus, avant
     toute lecture (`read_secret`) ; puis elle ouvre la clé, signe
     **l'empreinte de la demande** (le sha256 des octets lus), **le nom tapé et les 8 caractères**, sous le domaine
     `eregion.identity-operator/1`, avec une vie de 5 minutes, et dit l'heure de la signature à l'horloge
     du poste ;
   - elle dépose l'approbation à côté de la demande, `runs/console/identity/<id>.operator.json`, par le même
     `identity_remote.py` : depuis le descripteur du répertoire ouvert sans lien, écrite à part (exclusive,
     jamais à travers un lien, 0600, synchronisée), puis renommée dans ce même répertoire (jamais dans un
     répertoire de ce nom) ; le fichier à part retiré sur tout échec. `DRY_RUN=1` : tout, sauf le dépôt.
3. **`identity` la vérifie** (IR1cf, par `eregion_core/identity_operator.verify`), avec la clé qu'il épingle,
   jamais une clé lue dans `runs/` : la forme, la signature, la clé épinglée, la demande nommée par son
   `id` **et** par l'empreinte des octets qu'il a lus lui-même, la fraîcheur (5 minutes de vie au plus, une
   minute d'écart d'horloge entre les deux hôtes), **les 8 caractères tapés, comparés à l'object id de la
   proposition que la watch a signée** (IR1cm : jamais à la demande de la console ; un autre principal,
   `target_mismatch`, critique), le nonce réclamé dans son registre (`operator:<nonce>`).
   Puis il compare le nom tapé au nom qu'il relit dans Graph : un autre nom, et rien ne part. La
   vérification ne dépend pas de la garde de la clé : une approbation est la même, que la clé soit chiffrée
   ou non.

**La Q9.9, tranchée (Jonathan, 02/12) : la clé de l'opérateur est chiffrée par une phrase de passe.**
- *Pourquoi.* Les sessions de code (Claude Code, les agents des lots) tournent sous l'utilisateur de
  l'opérateur, sur le même poste : un fichier 0600 de `~/.eregion/operator/` est à elles, et aucune règle ne
  leur interdit ce chemin. **La garde de session est celle de la commande, pas celle de la clé** :
  `EREGION_AGENT_SESSION`, le worktree d'un lot et le terminal arrêtent une erreur, pas une session qui
  lirait le fichier et signerait sans passer par la commande. Chiffrée, la clé ne signe rien sans sa phrase,
  que seul l'opérateur connaît et tape.
- *Ce qui est codé* (`eregion_core/operator_key.py`) :
  - la phrase est tapée dans le terminal de l'opérateur (`getpass`), **à chaque signature**, et **deux
    fois** à `make operator-key` (deux phrases différentes : rien n'est tiré) ; jamais un argument, jamais
    une variable d'environnement, jamais écrite, jamais dite dans une sortie ni un message d'erreur ;
  - au moins 12 caractères ;
  - le format : la clé privée d'OpenSSH chiffrée (aes256-ctr, la clé dérivée par bcrypt, 64 tours, un tiers
    de seconde par signature), celui qu'écrit `ssh-keygen`. `cryptography` le lit et l'écrit **avec le
    paquet `bcrypt`**, désormais déclaré dans l'extra `dev` du poste (`pyproject.toml`, `make install`) :
    jusqu'ici il n'arrivait que par chromadb. Sa version verrouillée ne bouge pas (5.0.0, déjà dans
    `requirements/dev.txt` et `glorfindel.txt`) ; seule l'annotation de `dev.txt` change. Sans lui, la
    commande le dit (« make install »), jamais « mauvaise phrase ». Le PKCS#8 chiffré de `cryptography` a
    été écarté : sa dérivation (PBKDF2) n'a pas de nombre de tours réglable par cette bibliothèque
    (mesuré : elle se dérive en deux millisecondes), une phrase se casse donc vite hors ligne ;
  - au chargement, le coût se lit dans le fichier lui-même (`envelope`) : une clé en clair, chiffrée
    autrement qu'aes256-ctr et bcrypt, ou à moins de 64 tours (une clé importée trop faible) est refusée,
    comme une clé lisible par d'autres. Les répertoires que le module gère (`.eregion`, `operator`) s'ouvrent
    un à un sans suivre de lien, celui de la clé de l'utilisateur et en 0700 ; la clé s'ouvre depuis lui,
    jamais un lien, jamais en attente sur une FIFO. Une mauvaise phrase n'ouvre rien, et la commande ne
    signe rien ; une phrase que le terminal n'a pas donnée en texte (non UTF-8) est dite, jamais une trace.
- *Ce que la phrase ne borne pas.* Un poste compromis à la frappe (un enregistreur de touches) la prend
  quand l'opérateur la tape. **Une session de code peut aussi la prendre sans enregistreur** : elle tourne
  sous le même utilisateur, et peut changer ce que l'opérateur exécute (le dépôt qu'il lance, son venv, les
  fichiers de son shell) pour lire la phrase au moment où il la tape. C'est la limite assumée de la Q9.9 ; la
  clé matérielle la lèverait (ci-dessous) : une session ne la copie pas, et un toucher ne se rejoue pas.
- *Ce qui a été écarté, pour la Q9.9* :

| Réponse | Pourquoi non |
|---|---|
| un fichier 0600, en clair (la recommandation du premier tour) | une session de code le lit et signe : la garde de la commande ne protège pas la clé |
| une clé matérielle (FIDO2), branchée au poste | le geste demande un toucher : plus depuis le téléphone (MOB1) ; un autre format de signature dans le cœur (SSHSIG), un jour et demi de code. À reprendre si la phrase ne suffit plus |
| la clé sur le téléphone | il faudrait une application qui signe : Eregion n'en a pas, et le téléphone n'est qu'un terminal du poste |

**Les noms figés** :

| Quoi | Le nom |
|---|---|
| la clé publique épinglée chez `identity` | `EREGION_OPERATOR_KEY=ed25519:<base64 de 32 octets>` |
| la clé privée, sur le poste | `~/.eregion/operator/operator_ed25519` : clé privée d'OpenSSH chiffrée par la phrase de l'opérateur, 0600, son répertoire 0700, jamais à travers un lien, jamais sous `~/.glorfindel` ni `runs/` |
| tirer la clé, une fois | `make operator-key` : la phrase deux fois, puis la ligne d'épingle et l'empreinte ; une clé déjà là : sa phrase une fois, son épingle, jamais tirée de nouveau |
| le geste | `make identity-act REQUEST=<id> [DRY_RUN=1]` |
| le domaine signé | `eregion.identity-operator/1` |
| l'approbation | `runs/console/identity/<id>.operator.json` : `v`, `kind` (`operator_approval`), `id` (son nonce), `request` (`id`, `digest`), `typed`, `target_prefix` (IR1cm : les 8 premiers caractères de l'object id, lus sur Discord, en minuscules ; requis), `issued_at`, `expires_at`, `key`, `sig` |
| le geste sur Imladris | `scripts/identity_remote.py` (`read`, `deposit`), envoyé entier par `python3 -I -c` : aucun lien suivi, à aucun niveau |
| les refus | `malformed`, `unsigned`, `no_key_pinned`, `unknown_key`, `bad_signature`, `other_request`, `target_mismatch` (IR1cm), `not_yet_valid`, `too_long`, `expired`, `replayed`, `seen_store_unavailable` ; critiques (une carte, IR1cf) : `unsigned`, `unknown_key`, `bad_signature`, `other_request`, `replayed`, `too_long`, `target_mismatch` |
| les 8 caractères sur Discord | le champ « Confirm the target (make identity-act) » de la carte (`glorfindel/bot_identity.py`, IR1cm), tiré de la proposition signée par la watch, vérifiée par la clé que le bot épingle (`EREGION_WATCH_KEY`) |

**Deux horloges.** Le poste signe l'heure, Imladris la juge. Un refus `expired` ou `not_yet_valid` nomme
l'horloge du poste comme cause possible : celle de WSL dérive après une veille. Le geste qui la remet à
l'heure : comparer `date -u` sur les deux hôtes, puis, dans WSL, `sudo hwclock -s` (ou `wsl --shutdown`
depuis Windows) ; la commande dit l'heure de sa signature à l'horloge du poste.

**Pourquoi l'empreinte, et non des champs recopiés.** Le format de la demande est celui d'IR1cd. L'empreinte
lie tous ses champs, ceux qu'IR1cd ajoutera aussi : une console qui change un octet après le geste fait
refuser l'approbation (`other_request`). Ce que l'opérateur a vu, en entier, est exactement ce qui part.

**Pourquoi le nom n'est pas comparé sur le poste.** Le poste n'a que ce que la console a écrit : une
console compromise y mettrait le nom qu'elle veut. La seule comparaison qui compte est celle d'`identity`,
au nom qu'il relit dans Graph (§3.2). Si la demande d'IR1cd porte le nom de la cible, une comparaison
locale pourra s'ajouter, pour échouer plus tôt, jamais à la place de celle d'`identity`.

**Ce que le nom tapé ne borne pas, et ce qu'IR1cf y ajoute** (relecture croisée, 02/12). Le nom protège quand
l'opérateur tape celui qu'il veut, de mémoire : une console compromise qui vise un autre principal fait
refuser le geste. Il ne protège plus si l'opérateur recopie un nom que la console a choisi pour ressembler au
bon (l'affichage en `\uXXXX` le fait voir, sans l'empêcher), ni si deux principaux portent exactement le même
nom. Ce qu'IR1cf ajoute, dans `identity` : refuser quand le nom relu dans Graph n'est pas unique dans le
tenant (une lecture de plus, `Application.Read.All`) ; et la proposition de la watch, signée, nomme le
principal par son `id` : la demande doit le reprendre à l'octet. La console ne choisit donc pas la cible,
elle ne fait que reprendre celle de la watch.

**Ce qui a été écarté, pour la forme du geste** :

| Forme | Pourquoi non |
|---|---|
| Signer dans le navigateur (une clé WebCrypto dans la page de la console) | la console sert le code qui signe : compromise, elle signe ce qu'elle veut. C'est ce que la clé doit borner |
| Un code à usage unique (TOT1) tapé dans la console | la console relaie le code : compromise, elle montre une demande et en soumet une autre ; et le secret du code vit sur Imladris, que root tient. Il reste l'idée du restore (TOT1, #685) |
| Signer sur Imladris (un SSH, puis une commande là-bas) | la clé serait sur Imladris, et root la tiendrait (§9.3) : refusé en code (`operator_key.imladris_refusal`) |
| Une commande qui liste les demandes en attente, et en fait choisir une | l'opérateur approuverait une demande qu'il n'a pas cliquée ; `REQUEST=<id>` est exigé, la console le donne |
| La clé SSH de l'opérateur et `ssh-keygen -Y sign` | un autre format de signature (SSHSIG) à vérifier dans le cœur, quand les clés des services sont des Ed25519 bruts ; la clé de l'opérateur prend le format de fichier d'OpenSSH, pas sa signature |
| Un second humain (deux personnes) | Eregion a un opérateur ; chez un client, après la 1.0 |
| `make imladris-identity-act` (la règle de nom d'IML1b) | c'est le geste de l'opérateur, pas une commande d'Imladris, comme `make bench-run` ; et un nom court se tape mieux depuis le téléphone |

**`too_long` est critique** (relecture croisée, 02/12). Une approbation valable plus de 5 minutes est
refusée `too_long`. La signature est vérifiée avant le temps : une approbation `too_long` porte la
signature de la clé de l'opérateur, et la commande n'en écrit jamais. Elle dit donc un signataire changé, ou
un usage hors de la commande : elle est dans `CRITICAL`, et IR1cf en fait une carte. Les refus de l'horloge
(`expired`, `not_yet_valid`) restent ordinaires : une horloge de poste dérive.

**Branché après la fusion d'IR1ci** (#1499) : `EREGION_OPERATOR_KEY` dans l'environnement d'`identity`
seul (`docker-compose.yml`, entre guillemets ; `IDENTITY_ENV` de `tests/unit/test_identity_place.py`), dans
`host.env.example`, au §3.7 et au §4 d'[`identites.md`](identites.md) (`cle-operateur`) ; et
`host_env.py --check` refuse, avant le push, une épingle qu'`identity` ne lirait pas, et, l'interrupteur
posé (`EREGION_IDENTITY_QUEUE=1`), son absence.

**Fait par IR1cd** (#1505, fusionné ; sa file au §9.14) : une demande d'identité nommée par un `id` de 32
hex, son fichier `<id>.json`, du JSON strict ; une vie assez longue pour le geste, 15 minutes (les 120 s de
la file d'actions ne laissent pas le temps d'ouvrir un terminal et de taper une phrase) ; `waiting()` ignore
`<id>.operator.json`.

**Ce qui reste à brancher, dans les lots voisins** :
- **IR1cf** : `identity` lit la demande une fois, vérifie l'approbation sur ces octets-là
  (`identity_operator.verify`, avec la proposition que `proposal_refusal` lui a rendue : `proposal=`, IR1cm),
  compare `typed` au nom relu dans Graph, attend tant qu'il n'y a pas
  d'approbation (`operator_gesture_missing` à l'expiration de la demande), fait une carte d'un refus
  critique (`too_long` compris), refuse un nom relu qui n'est pas unique dans le tenant, et une demande dont
  la cible n'est pas, à l'octet, celle de la proposition de la watch ;
- **IR1ce** : la carte donne la commande exacte, `make identity-act REQUEST=<id>`.

Les tests : `tests/unit/test_identity_operator.py`, `tests/unit/test_operator_key.py`,
`tests/unit/test_identity_act.py` (un faux `ssh` qui joue `identity_remote.py`), `--check` dans
`tests/unit/test_identity_place.py` ; les mutants M9124–M9135, M9148–M9153, M9174–M9181 et M9188–M9189
(`scripts/mutants/IR1ch.py`).

**Ce qu'IR1cl ferme** (#1511, 04/12 ; la seconde relecture croisée d'IR1ch). Six points ; aucun n'ouvrait
rien tant que la console (IR1ce) et l'exécuteur (IR1cf) n'existent pas, tous sont à fermer avant la preuve au
banc (IR1e).
1. **La cible, montée dans un cadre fixe.** Avant le JSON, la commande écrit « What you approve » : le verbe,
   le tenant et **l'object id du principal**, tirés de la demande. Le cadre juge comme l'exécuteur : une
   demande dont le verbe n'est pas un de ceux d'`identity` (`identity_queue.VERBS`), dont le tenant n'a pas
   la forme qu'`identity` lit (`identity_queue._TENANT` : de 1 à 64 caractères parmi `a-z`, `0-9`, `_`,
   `-` ; ni un homoglyphe, ni un blanc qui ferait voir une fausse ligne `│ principal` sur un terminal
   étroit) ou dont la cible n'est pas un GUID tel qu'`identity` le lit (`identity_queue._GUID` :
   `8-4-4-4-12` chiffres hexadécimaux, minuscules ou majuscules) n'est ni montrée ni signée. L'avertissement
   « hors d'ASCII » porte désormais sur le **document décodé** (`out_of_ascii`), plus sur ses octets : un
   `а` cyrillique écrit `\u0430` dans un JSON tout en ASCII est signalé. **Tranché par Jonathan le 04/12
   (option A)** : une confirmation de l'object id lue ailleurs que dans la console, les 8 premiers
   caractères tapés depuis la carte Discord ; faite par IR1cm (ci-dessous).
2. **Le fichier d'hôtes, réduit à la clé vérifiée.** `HOST_SSH_FINGERPRINT` est exportée par `make
   identity-act-go` (`IDENTITY_H0_FINGERPRINT`) ; la commande relit le `known_hosts` dédié, en prend la
   première ligne Ed25519 dont la clé porte cette empreinte (les autres lignes, les autres clés, ignorées),
   la réécrit pour l'hôte d'Imladris (`<IPv4> ssh-ed25519 <clé>`, rien d'autre de la ligne lue) et la
   copie dans un fichier privé (0600, un répertoire `mkdtemp` 0700), le seul que voit SSH, pour la lecture
   **et** le dépôt ; elle le retire en sortant. Le chemin de cette copie passe entier dans
   `UserKnownHostsFile=` : un répertoire temporaire qui n'est pas un chemin absolu simple (un blanc, qui
   nommerait un second fichier ; un `%`, un `$` ou un `~`, que SSH développe) est refusé avant tout appel à
   SSH (« set TMPDIR to a plain path »). Une clé absente ou une empreinte qui ne correspond à aucune ligne : rien n'est lu. La commande
   SSH n'est plus passée telle quelle : elle doit avoir exactement la forme épinglée (`-F none`, les options
   de la liste blanche, une seule fois chacune, `-i` un chemin simple, `user@IPv4`), puis elle est **refaite**
   à partir de ce qui a été vérifié (`ssh_form`). Pour les autres cibles, IR1cj (#1502) épingle le fichier
   lui-même : `known_host.sh` et `ssh_opts.sh check` refusent un fichier d'hôtes qui porte une autre clé
   que celle de l'empreinte, ou une ligne `@cert-authority` ou `@revoked` ; et `-F none`,
   `GlobalKnownHostsFile=/dev/null`, `UpdateHostKeys=no` sont dans `HOST_SSH_OPTS`, pour toutes.
3. **Un seul répertoire de demandes.** `identity_remote.py` ne porte plus de chemin : il demande à Compose,
   dans `~/eregion`, la source du montage `/app/runs/console/identity` du service `identity` (`docker
   compose --profile identity config --format json identity`, son `.env` et `EREGION_RUNS` compris : ce
   avec quoi `identity_host.sh` le démarre). Un montage bind, absolu, normalisé, sous le home et pas le
   home lui-même ; sinon le code 11, rien de lu ni d'écrit. Chaque répertoire, de l'utilisateur.
4. **Les bornes accordées.** Une approbation tient en 4 Kio (`identity_operator.MAX_BYTES`, et
   `APPROVAL_MAX` sur Imladris) : le nom le plus large (256 caractères hors du plan de base, chacun
   `\uXXXX\uXXXX`) y tient ; `sign` refuse d'en écrire une plus grande, rien n'est signé.
5. **Les nombres, montrés tels que signés.** `loads_strict` refuse un nombre qu'un double ne tient pas tel
   qu'il est écrit (`Decimal(lexème) == Decimal(repr(float))` : ni `9007199254740993.0`, ni `1e-4000`, ni
   `0.30000000000000000001`) et un entier au-delà de 2^53 − 1 (I-JSON, RFC 7493) : un autre lecteur ne
   lirait pas la même valeur. Le côté sûr : refuser, plutôt qu'afficher un lexème qu'un lecteur arrondirait.
6. **Le reste.**
   - *Le dépôt incertain.* Sur Imladris, le code 9 dit « renommée, son répertoire non synchronisé » :
     l'approbation peut être en place. Le code 10 dit « rien d'écrit » (une écriture courte ou nulle est
     reprise jusqu'au dernier octet, sinon refusée : jamais une approbation tronquée), le code 11 « rien de
     lu ni d'écrit ». La commande ne dit « rien de déposé » que pour les codes qui le garantissent (2, 5, 6,
     7, 8, 10, 11) ; tout autre code, un échec de SSH ou un délai dépassé : « l'approbation peut être à côté
     de la demande — `identity` la prend si elle y est, dans les 300 s ; pour en être sûr, refaites le geste :
     une approbation neuve la remplace ».
   - *`too_long` reste critique.* La durée signée est jugée avant l'horloge : une approbation de 10 minutes
     signée 2 minutes en avance est `too_long`, critique, jamais `not_yet_valid`.
   - *Le registre entre deux processus.* Un test lance deux vrais processus qui vérifient la même
     approbation au même instant sur le même registre : l'un la prend, l'autre lit `replayed` (le verrou de
     `action_queue._between_processes`, déjà mesuré par M5437).
   - *Les noms du §9.7*, figés ici ; *les deux refus de `--check`* étaient déjà dits dans
     [`operations.md`](../operations.md) (IR1ch).

Les tests : `tests/unit/test_identity_act.py` (un faux `ssh`, un faux `docker` qui rend le montage),
`tests/unit/test_identity_operator.py` ; les mutants M9619–M9628, M9675–M9676 (`scripts/mutants/IR1cl.py`).

**Ce qu'IR1cm ferme** (#1611, 04/12 ; le point 1 de #1511, décision de Jonathan, option A). Une console
compromise dépose une demande pour une proposition B pendant que l'opérateur croit approuver la carte A : le
cadre, le JSON et le nom (que l'opérateur recopie) viennent tous d'elle. IR1cm ajoute **un second canal** :
- **La commande** (`make identity-act`), après le nom, demande les 8 premiers caractères de l'object id du
  principal, **tels que la carte Discord les montre**. Exactement 8 caractères parmi `0-9`, `a-f`, majuscules
  acceptées, comparés en minuscules ; 7, 9, un caractère hors de l'hexadécimal, un blanc : rien n'est signé,
  aucune phrase de passe demandée. Pour que l'opérateur ne les recopie pas depuis ce que la console a écrit,
  **le cadre et le JSON les masquent** : `│ principal  ********-1111-…`, `"target": "********-…"` ; les 28
  derniers caractères, immuables, restent montrés, sauf une suite des 8 caractères qu'ils porteraient
  (masquée elle aussi : le sens sûr). La confirmation dit l'object id ainsi tapé
  (`object id a1b2c3d4-…? [y/N]`). La console signe aussi les autres chaînes libres de la demande
  (`by.name`, `service`, `card`) : elle pourrait y écrire ces 8 caractères. Relecture r1 : **toute suite
  de ces 8 caractères**, dans n'importe quelle ligne que la commande affiche avant la question (l'en-tête,
  le cadre, le JSON), est masquée en `*` : sans égard à la casse, et coupée par des blancs, des tirets, une
  ponctuation, un échappement JSON (`\n`) ou un caractère écrit `\uXXXX` (un invisible). Le masquage plutôt
  que le refus : une chaîne légitime peut les porter par hasard (un nom de service, l'id d'une carte), et
  rien ne doit empêcher un geste légitime. Relecture r2 : chaque barre oblique inverse est lue avec le
  caractère qui la suit, jamais seule ; chaque position n'a qu'une lecture, et une demande pleine d'échappements
  (`\\`, `\"`) est masquée en un temps linéaire, au lieu de figer la commande. **Limites connues** :
  deux moitiés séparées par une lettre ou un mot (« A1B2 then C3D4 »), réparties sur deux champs, épelées
  ou encodées autrement (pleine chasse écrite `\uff41`, base64, à l'envers) ; et l'id de la demande que
  l'opérateur tape lui-même (`REQUEST=`, 32 caractères choisis par la console), redit à l'étape
  1/3 avant que la cible soit lue. Seule la carte Discord fait foi : l'opérateur qui la lit n'a besoin de rien d'autre.
- **L'approbation** porte un champ signé de plus, `target_prefix` : requis, 8 caractères hexadécimaux en
  minuscules. Une approbation sans lui (le format d'IR1ch) est `malformed` : aucun repli vers l'ancien format.
  Le domaine reste `eregion.identity-operator/1` : l'ensemble exact des champs est signé et vérifié, une
  approbation de l'ancien format ne se lit donc jamais comme une nouvelle, et aucune n'a été déployée. Les
  4 Kio tiennent (le nom le plus large plus 8 caractères).
- **La vérification** (`identity_operator.verify(…, proposal=…)`) compare ces 8 caractères à ceux de l'object
  id de **la proposition que la watch a signée** (`proposed_prefix` : `plane` `identity`, `target.id` un GUID),
  celle que `identity_queue.proposal_refusal` rend, jamais à la `target` de la demande. Une proposition qui ne
  nomme aucun object id ne prend aucune approbation (fermé par défaut). Le refus, **`target_mismatch`**, est
  **critique** : l'opérateur a signé un autre principal que celui que la watch propose, la console lui a donc
  montré ou demandé une autre cible (ou il a mal lu). Il vient après `other_request`, avant la durée,
  l'horloge et le nonce : le nonce n'est pas pris.
- **La carte Discord** (`glorfindel/bot_identity.py`, le champ « Confirm the target (make identity-act) »)
  montre, pour chaque proposition lourde de la carte, le verbe, le nom du principal et ses 8 caractères,
  **tirés de la proposition signée** : vérifiée par la clé de la watch que le bot épingle (`EREGION_WATCH_KEY`,
  `action_queue.watch_refusal`), du plan `identity`, signée pour cette carte. Une proposition qui ne tient
  pas est dite non montrée, jamais ses caractères ; sans clé épinglée, le champ le dit et ne montre rien. Les
  autres champs de la carte viennent toujours du magasin, que la console écrit aussi : **seul ce champ fait
  foi**.

**Ce que la confirmation tient, et sa limite.** Elle borne une console compromise seule : quoi qu'elle montre
ou dépose, l'opérateur tape ce que la watch a signé, et `identity` compare à ce que la watch a signé. Elle ne
borne pas un attaquant qui tient **à la fois la console et Discord** (le serveur, le jeton du bot, ou le bot
et l'environnement où il épingle la clé de la watch) : il montre la même fausse cible sur les deux canaux.
Elle ne borne pas non plus un opérateur qui ne lit pas la carte. Le webhook de la watch (`card_payload`) ne
montre pas encore les 8 caractères : le bot est le chemin. **Le déploiement livré ne la tient pas encore** :
le service `bot` de `docker-compose.yml` ne reçoit pas `EREGION_WATCH_KEY` ; avec lui, la carte dit « not
shown: the bot pins no watch key » et aucune approbation ne se tape depuis elle, tant que la clé n'est pas
donnée au bot. Une suite le portera, après IR1cj (le compose est hors de ce lot).

Les tests : `tests/unit/test_identity_operator.py`, `tests/unit/test_identity_act.py`,
`tests/unit/test_bot_identity.py` ; les mutants M9743–M9748, M9784–M9787 (`scripts/mutants/IR1cm.py`).

### 9.14 La file d'identité et la proposition : ce qu'IR1cd a figé (#1505, 02/12)

Le §9.13 est celui d'IR1ch (le geste de l'opérateur, #1503) ; IR1cd prend le suivant pour ne pas le croiser.
IR1cd écrit la file, sur le modèle de celle du restore (`eregion_core/restore_queue.py`), et la proposition
que la watch signe sur la carte. Rien n'agit encore : `identity` (IR1cf) la lira, la console (IR1ce) y
déposera. Aucune réponse n'est un choix de produit : des noms, des formats et une durée, fixés dans le lot.

**La proposition** (§3.2, point 2 ; §9.5, étape 4). Sur une carte `identity_change` dont le plan est celui du
tenant de test, la watch signe une proposition **par verbe du plan que l'exécuteur peut faire**
(`identity_queue.proposal_fields`) : un item `by: executor`, un verbe de la liste fermée, son poids dit, l'`id`
d'objet de sa cible lu (un GUID), et ceux de son application quand le plan les porte. Elle la signe depuis le
plan qu'elle vient d'écrire elle-même (l'argument d'`escalations.record`), jamais depuis une carte relue dans
le magasin, qui a d'autres écrivains ; une autre carte n'en reçoit aucune, ni un autre processus (la console,
le bot, la CLI n'ont pas sa clé). La carte les tient dans `identity_proposals`. Chacune :

| Champ | Ce qu'il dit |
|---|---|
| `v`, `kind`, `plane` | `1`, `proposal`, `identity` : signés avec le reste. Le domaine est celui de la file d'actions (`eregion.action-queue/1`), mais ses champs ne sont pas ceux d'une proposition d'une VM : l'une ne se lit jamais comme l'autre |
| `card`, `item` | la carte, et le numéro de l'item du plan |
| `verb`, `weight` | le verbe et son poids, tels que le plan les dit (IR1ca) : `heavy`, la clé de l'opérateur ; `light`, un clic |
| `tenant` | celui du plan : `dir_tenant`, le seul où un exécuteur agit pour la 1.0. Une carte du tenant de la watch (« ») n'a pas de proposition : aucun exécuteur ne la prendrait (§9.11) |
| `target` | `type`, `id` (l'`id` d'objet du principal), `application`, `app_id`, `name` (au plus 200 caractères, montré, jamais un identifiant) |
| `evidence` | `correlation_id` et `event_id` de la ligne du journal : ce qu'`identity` relira dans le workspace (§3.3, garde 6). Le plan porte désormais `event_id` |
| `issued_at`, `seq`, `key`, `sig` | l'heure, le compteur et la signature de la watch (SEC19) |

**La demande** (§9.5, étape 5). Un fichier, `runs/console/identity/<id>.json`, son `id` égal au nom (128 bits
en hexadécimal), signé par la clé de la console (sa clé de la file d'actions, décision Q1 de FS1) sous son
propre domaine, **`eregion.identity-request/1`** : jamais lu comme une demande d'action, de restore, ni comme
l'approbation de l'opérateur (`eregion.identity-operator/1`). Ses champs, exactement : `v`, `kind`
(`identity_request`), `id`, `service`, `by`, `verb`, `tenant`, `target` (l'`id` d'objet de la cible, un GUID),
`card` (`id` et `proposal`, l'empreinte de la proposition), `issued_at`, `expires_at`, `key`, `sig` ; au plus
4 Kio. Le verbe est celui de la proposition, **ou son retour** (`UNDO` : `entra_enable_principal` pour
`entra_disable_principal`), demandé sur la même proposition ; le registre des exécutions d'IR1cf les compte
à part (`consumed_key` : la proposition et le verbe), chacun une fois. **Le retour n'est pris qu'une fois son
verbe exécuté sur cette proposition-là** (relecture 1) : léger, un clic sans la clé de l'opérateur, il
réactiverait sinon un principal désactivé à la main ou par une autre carte, ou brûlerait le vrai retour ; avant,
`nothing_to_undo`.

**Sa vie : 15 minutes** (`MAX_LIFETIME_S = 900`), et non les 120 s de la file d'actions. L'opérateur doit avoir
le temps d'ouvrir un terminal, de lire la demande montrée et de taper le nom (IR1ch) ; son approbation vit 5
minutes à elle, à l'intérieur de celle-ci. Au-delà, la demande est refusée (`expired`) : la console redemande.

**La vérification** (`identity_queue.verify`), de la moins chère à la plus chère, sans réseau : l'interrupteur
d'abord, puis la lecture bornée, la forme, **le nom** (`name`, celui du fichier, que `waiting` donne : l'`id`
signé doit l'être, sinon `malformed`, « its name is not its nonce », avant le débit et le nonce ; l'approbation
`<name>.operator.json` et le reçu vont par ce même nom), une signature, la clé épinglée pour ce répertoire
(`EREGION_QUEUE_KEYS`, la copie d'`identity`), la signature tient, le service, l'heure (30 s d'écart, 15
minutes de vie), le débit (6 par minute), le nonce, le verbe (liste fermée, et permis à ce service), les
identifiants en ASCII. Puis `proposal_refusal` lie la demande à sa carte : la carte attend, c'est une carte
d'identité, elle porte la proposition que la demande nomme par son empreinte, signée par la clé de la watch
épinglée chez `identity`, pour cette carte, ce verbe ou son retour, cette cible et ce tenant, jamais exécutée.

**Le registre des nonces** est celui d'`identity`, dans son répertoire (`~/.eregion/identity/seen.json`, le
montage d'IR1ci) : `request:<id>` pour une demande, à côté d'`operator:<nonce>` pour une approbation (IR1ch).
Il est écrit, durablement, avant que rien ne parte. `identity` vérifie la demande d'un verbe lourd une fois
l'approbation de l'opérateur posée à côté : le nonce n'est pris qu'une fois.

**La relève** (`waiting`, relecture 1). Elle ne nomme que les demandes : un fichier régulier `<id>.json`, jamais
un lien ni un répertoire, jamais une approbation (`<id>.operator.json`), jamais une demande plus vieille que sa
plus longue vie (son heure d'écriture, plus 15 minutes et l'écart). Dans leur ordre (triées), par lots de
`limit` : le lecteur repart après le dernier `id` reçu (`after`), puis reprend du début. Un lot de demandes qui
restent (un verbe lourd qui attend le geste) ne cache donc jamais les suivantes. Au plus 4 096 entrées
regardées : 6 par minute pendant 15 minutes en font 90.

**L'interrupteur, `EREGION_IDENTITY_QUEUE`** (Q9.5), à `1` seulement, éteint par défaut. Éteint, la console ne
dépose rien (`deposit`) et la vérification ne prend rien (`queue_off`), quelle que soit la signature. Ni
`EREGION_ACTION_QUEUE`, ni `EREGION_RESTORE_QUEUE` n'allume rien de l'identité. `identity` refusera de
démarrer sans lui (IR1cf).

**Le bot montre, il n'agit pas** (décision Q5 du 05/11). Il ne peut demander aucun verbe d'identité
(`SERVICE_VERBS["bot"]` est vide) : `deposit("bot", …)` refuse, et une demande signée par sa clé est
refusée `verb_not_allowed`, un refus critique (une carte, décidée par le code, IR1cf). Aucun module du bot
n'importe la file d'identité. Il montre en revanche, depuis IR1cm (§9.13), les 8 premiers caractères de
l'object id d'une proposition lourde (`glorfindel/bot_identity.py`) : depuis la proposition elle-même, sa
signature vérifiée par la clé de la watch qu'il épingle, le type de carte et le champ (`identity_change`,
`identity_proposals`) écrits chez lui, comparés à ceux de la file par un test.

**Les refus** : ceux de la file d'actions, quand le cas est le même (`malformed`, `unsigned`, `no_key_pinned`,
`unknown_key`, `bad_signature`, `wrong_service`, `not_yet_valid`, `too_long`, `expired`, `replayed`,
`seen_store_unavailable`, `unknown_verb`, `verb_not_allowed`, `rate_limited`, `proposal_missing`,
`proposal_mismatch`, `proposal_consumed`, `card_not_pending`, `not_ascii`), `queue_off`, `nothing_to_undo`, et les gardes
d'`identity` du §3.3, dont les codes sont fixés ici pour qu'ils tiennent en une liste fermée (`not_enrolled`,
`zone`, `never_target`, `operator_gesture_missing`, `evidence_mismatch`, `nothing_to_do`, `beyond_contract`).
Critiques : `unsigned`, `unknown_key`, `bad_signature`, `wrong_service`, `replayed`, `verb_not_allowed`,
`never_target`, `evidence_mismatch`. IR1cf y ajoute les siens (ci-dessous) : `not_executed`, `proposal_too_old`,
`name_not_unique`, `unreadable`, `card_rate`, `tenant_rate`, `register_unavailable`.

**Ce qui reste à brancher** :
- **IR1ci** (#1499, fusionné) : `runs_layout` nomme `console/identity` et `runs/identity/`, ce que
  `request_dir` suit ; IR1cd a posé `EREGION_IDENTITY_QUEUE` dans l'environnement de la console
  (`docker-compose.yml`, service `war-room`, entre guillemets comme chez `identity`), jamais dans `x-env`, que
  le bot reçoit aussi (`tests/unit/test_identity_place.py`) ;
- **IR1ce** (#1652, branché, ci-dessous) : un clic dépose la demande (`deposit("console", card_id=…,
  proposal=…, by=…)`), le retour d'un clic (`verb="entra_enable_principal"`, une fois l'aller fait), puis la
  commande `make identity-act REQUEST=<id>` ; en résolvant une carte, la console retire ses demandes d'identité.

Les tests : `tests/unit/test_identity_queue.py`, `tests/unit/test_identity_queue_watch.py` (le plan d'IR1ca sur
un faux Graph du tenant de test) ; les mutants M9154–M9165 et M9182–M9187 (`scripts/mutants/IR1cd.py`).

**Ce qu'IR1cf a branché** (#1603, 05/12) : l'exécuteur, `glorfindel/identity_executor.py`, sur le modèle
de `restore` (`glorfindel/restore_executor.py`). Il ne fait que le verbe du §9.2 et son retour
(`entra_disable_principal`, `entra_enable_principal`) ; tout autre verbe de la liste est refusé
(`not_executed`), comme une demande d'un autre tenant que `dir_tenant`.

- **Son démarrage** (`startup_refusal`) : l'interrupteur, les deux tenants nommés à part (IR1cb), la liste
  `never_target` du tenant de test lisible, les clés épinglées (la watch, la console, l'opérateur), aucun
  réglage régional (CERT2), la sonde du point de jeton silencieuse (IR1ci), et le magasin des cartes présent
  (il relit la carte à chaque regard). Puis son contrat (`identity_contract.start`) : passif, il sort. Un seul
  exécuteur par `HOME` (un `flock`).
- **L'ordre de ses gardes**, de la moins chère à la plus chère, sans écriture dans Graph avant son registre :
  le reçu `received` (une demande n'est jamais jugée deux fois) ; `verify` (le nonce pris) ; la carte relue,
  puis `proposal_refusal`, les verbes de son registre comme consommés ; puis `identity_operator.verify` sur les
  mêmes octets, **avec la proposition que `proposal_refusal` rend**, jamais une proposition venue de la demande
  ni de la console (IR1cm : les 8 caractères tapés y sont comparés) ; le verbe exécuté, et pour l'aller, le
  verbe que la carte propose (une carte qui propose la réactivation ne vaut jamais une désactivation) ; l'âge
  de la proposition ; `never_target` sur les ids de la proposition, avant toute lecture ; le contrat relu
  (`beyond_contract`) ; l'inscription (`not_enrolled`, `zone`) ; la preuve relue dans le workspace
  (`evidence_mismatch`) ; **puis** le débit ; le principal lu dans Graph : son nom porté par lui seul dans le
  tenant (`name_not_unique`), le nom tapé égal à celui que Graph lit (`operator_gesture_missing`), son état
  (`nothing_to_do`) ; la carte relue une dernière fois (`card_not_pending`). Puis son registre, puis Graph,
  puis Graph relu. Le débit passe après les gardes dont le refus est critique (relecture r1 d'IR1cf) : une
  carte retenue par l'heure ne cache jamais une cible interdite ni une preuve absente. L'inscription (des
  lectures dans Graph) et la preuve se lisent donc avant le débit : des lectures seules, sur une demande signée et, pour l'aller, approuvée, dont le volume
  reste borné par les gestes de l'opérateur et le débit de la file.
- **Une demande qui attend le geste de l'opérateur** n'attend que si elle peut encore agir : déposée par la
  console, signée par une clé épinglée de la console, son nonce libre (lu sans être pris,
  `SeenFile.holds`), le verbe de l'aller, une durée de vie dans la borne, émise sans avance d'horloge, pas
  expirée, sa carte en attente. Sinon elle est jugée tout de suite : une demande forgée, rejouée ou trop
  longue fait sa carte critique au premier regard, jamais à l'expiration de la carte.
- **La liste critique** : celle de la file, plus `too_long` (la console n'en écrit jamais), plus celle de
  l'approbation de l'opérateur, en une ligne (`CRITICAL = iq.CRITICAL | {"too_long"} | iop.CRITICAL`) :
  `target_mismatch` (IR1cm) y entre. Un refus critique fait une carte décidée par le code ; un registre
  illisible aussi (`register_unavailable`), à l'aller comme au retour. Au plus une carte par service, par
  code et par heure.
- **Une issue inconnue fait une carte** : un verbe dont Graph a pu agir sans qu'`identity` le sache — un
  appel qui échoue (`failed`), une écriture que Graph relu ne montre pas (`done` sans `held`), un verbe coupé
  par un arrêt (`interrupted`, vu au redémarrage) — fait une carte `identity_uncertain` (haute, jamais une
  décision) : un humain vérifie le principal à la main.
- **Son registre des exécutions** (`glorfindel/identity_register.py`, `~/.eregion/identity/executions.json`,
  le montage d'IR1ci) : une entrée par `consumed_key`, écrite durablement (le fichier puis son répertoire,
  `fsync`) et sous verrou **avant** l'appel à Graph (`claimed`), puis `done` (Graph relu : `held`, l'état
  d'avant et d'après), `failed` (le verbe reste pris : Graph a pu agir, un humain vérifie) ou `interrupted`
  (un arrêt entre les deux, au redémarrage : jamais rejoué). Un verbe refusé par sa garde d'état
  (`nothing_to_do`) n'écrit rien : il ne brûle ni lui-même ni son retour.
- **Le retour borné** : il n'est pris que si le registre dit que ce verbe-là, sur cette proposition-là, a été
  fait par `identity` (`done`, le principal vu actif juste avant) ; sinon `nothing_to_undo`. Le principal
  doit encore être désactivé.
- **L'âge d'une proposition** : 24 h au plus (`PROPOSAL_MAX_AGE_S`), lu dans son `issued_at` signé, pour
  l'aller ; au-delà, `proposal_too_old`, une étape de l'humain. Le retour n'a pas de borne d'âge à lui : il
  suit un aller fait.
- **Le débit, l'option C de Jonathan (04/12)** : **un verbe par carte** (son retour à part, `card_rate`) et
  **un verbe par heure pour tout le tenant de test**, retour compris (`tenant_rate`). Un retour après une
  désactivation attend donc la fin de l'heure. Jugé après les gardes critiques (l'inscription et la preuve
  déjà lues) et avant la lecture du principal dans Graph, puis de nouveau sous le verrou de la prise. Un refus du débit fait une carte `identity_held` (moyenne, jamais une décision) qui dit
  quand le verbe suivant peut partir.
- **Une carte close ne rouvre rien** : à chaque regard sur une demande qui attend le geste de l'opérateur,
  la carte est relue ; une carte qui n'attend plus refuse la demande (`card_not_pending`), son nonce pris.
  Elle est relue encore juste avant la prise du registre, après la lecture de Graph et de la preuve : une
  carte close pendant ces lectures n'est jamais suivie d'un verbe. Reste une fenêtre de quelques
  millisecondes entre cette relecture et l'écriture dans Graph, et une carte close pendant l'écriture : le
  verbe part quand même, son reçu et son registre le disent. Reste aussi une carte close puis rouverte entre
  deux regards (2 s). Les deux sont dits au modèle de menace (§7).
- **Ses reçus** (`eregion_core/identity_receipts.py`) : `runs/identity/<service>-<id>.json` (`received`,
  puis `refused`, `done` ou `failed`) et `runs/identity/status.json` (toutes les 10 s : ses épingles, ses
  refus, le débit), signés par sa propre clé (`~/.eregion/identity/identity_ed25519`, publique dans
  `EREGION_IDENTITY_KEY` pour qui les lit) sous son propre domaine, **`eregion.identity-executor/1`**.
- **Ce que porte un reçu : la carte et le verbe** (IR1cn, #1666, 05/12). `refused`, `done` et `failed` disent la
  carte, le verbe et la cible de la demande dès qu'elle est vérifiée (`identity_queue.verify`), vides avant. Le
  reçu `received` est écrit deux fois : vide, avant toute lecture (une demande n'est jamais jugée deux fois),
  puis de nouveau une fois la demande vérifiée, avec sa carte, son verbe et sa cible — jamais avant : un texte
  du dehors n'entre dans un reçu qu'une fois vérifié. `interrupted` (un `failed` écrit par `recover` au
  redémarrage, pour un reçu resté `received`) les lit là où ils restent quand la demande est partie :
  **l'entrée du registre** du verbe que ce jugement a pris (`Register.of_request`, gardée 30 jours, écrite de
  la demande vérifiée), **sinon le reçu `received`** (signé par `identity` une fois la demande vérifiée). Ni
  l'un ni l'autre — une demande coupée pendant sa vérification, ou avant sa prise par un `identity` d'avant
  IR1cn — : le reçu `interrupted` reste sans carte, et un lecteur le rattache par l'id de sa demande, s'il
  l'a encore.
- **Jamais la carte d'un autre jugement du même id** (relecture r1, constat 1). L'entrée du registre n'est
  prise que si elle vient du jugement de ce reçu : la même demande, le même service (`claim` l'écrit dans
  l'entrée) et la même heure (`claim` et le reçu `received` reçoivent le même `now` de `judge`, au même format
  à la milliseconde, et ni `settle` ni le passage à `interrupted` ne la réécrivent). Un fichier du même nom
  dans la file du bot (les id se lisent dans les reçus, en 0644), ou la même demande revenue après le balayage
  de son reçu, coupés pendant leur vérification, ne disent donc aucune carte : jamais celle de la demande de
  la console qui a pris son verbe. L'heure seule ne suffit pas : un `poll` à qui l'on donne son `now` juge la
  console puis le bot à la même heure ; le service seul non plus : la même file rejouée. Une entrée d'un
  `identity` d'avant IR1cn ne nomme pas son service : son heure seule la dit, et aucun reçu écrit depuis ne
  porte l'heure d'une prise d'avant.
- **Rien d'autre ne change** : aucun verbe de plus, la prise sous verrou, les débits, `PROPOSAL_MAX_AGE_S`,
  `RECEIPT_KEEP_S`. La watch d'IR1d (§9.17) ne croit qu'un reçu `done` : une écriture dont le reçu est
  `interrupted` ouvre toujours sa carte critique, dans tous les cas. Sa raison est plus juste quand `identity`
  redémarre dans la fenêtre de l'écriture (le reçu `interrupted` est signé au redémarrage, et la watch ne
  garde que les reçus signés entre 2 minutes avant et 5 minutes après l'écriture, `AFTER_S`/`BEFORE_S`) :
  « says failed, not done » ; sinon « out of the write's window ». Avant IR1cn : « no receipt of identity for
  this principal ».
- **Les demandes expirées balayées** : la console balaie son répertoire en déposant
  (`identity_queue.sweep_requests`, plus d'une heure), `identity` le montant en lecture seule.
- **Graph et la preuve**, sous son seul certificat, jamais `DefaultAzureCredential` :
  `glorfindel/providers/azure/entra_write.py` (le principal, les principaux d'un nom, `accountEnabled`,
  aucune redirection suivie) et `identity_evidence.py` (la ligne d'`AuditLogs` ou
  d'`AADServicePrincipalSignInLogs` que la proposition nomme, sur sa cible, les 3 derniers jours). **Deux
  hypothèses à mesurer au banc (IR1e)** : Log Analytics Reader au groupe suffit à lister son workspace et à
  le lire ; Directory Readers suffit aux lectures de l'inscription.
- **Ce qui reste** : le magasin des cartes n'est pas monté chez `identity` (le compose d'IR1ci ne lui donne
  pas `~/.glorfindel`) : `identity` refuse de démarrer tant qu'on ne l'a pas décidé, dans le compose et
  `identity_host.sh` (IR1ck, sous le CODEOWNERS). **La décision porte sur la lecture et l'écriture** :
  `identity` relit les cartes, et il en écrit (ses refus critiques, `identity_held`, `identity_uncertain`) ;
  un montage en lecture seule laisserait ses cartes sans magasin. **Tranché A par Jonathan le 07/12** :
  `identity` lira le magasin en lecture seule et déposera ses cartes, signées, dans `runs/identity/`, que la
  watch ouvre (la règle de FS1 : seule la watch écrit). Ce n'est pas encore codé : un lot de suite le fait
  avant le premier vrai verbe ; d'ici là, le magasin n'est pas monté, `identity` refuse de démarrer
  (`identity_executor.startup_refusal`) et écrit encore ses cartes lui-même (`escalations.record`). La
  console (IR1ce) lit ses reçus (ci-dessous).

Les tests d'IR1cf : `tests/unit/test_identity_executor.py` (un faux Graph, un faux workspace) ; les mutants
M9752–M9763 et, après la relecture r1, M9808–M9813 (`scripts/mutants/IR1cf.py`) ; ceux d'IR1cn, M9867, M9868, M9871, M9872 et M9876, et après la relecture r1 M9668 et M9669
(`scripts/mutants/IR1cn.py`).

**Ce qu'IR1ce a branché** (#1652, 05/12) : le côté console de la file, `eregion_console/identity_requests.py`,
derrière `EREGION_IDENTITY_QUEUE=1`. La console dépose ; elle n'agit jamais, ne signe aucune approbation de
l'opérateur et n'attend rien.

- **Le bouton.** Chaque proposition que la watch a signée sur une carte d'identité a son bouton (« Ask
  entra_disable_principal »), avec le principal visé : son nom et les 8 premiers caractères de son object id
  (l'id entier au survol). Le clic (`POST /api/identity/request/<carte>`, le condensé de la proposition)
  dépose `deposit("console", card_id=…, proposal=…, by=…)` : la proposition est celle de la carte telle que
  le magasin la tient, prise par son condensé, jamais celle de la page. Pour un verbe lourd, la réponse et la
  carte donnent la commande du poste, `make identity-act REQUEST=<id>` : la signature reste sur le poste.
- **Le retour.** Une fois le reçu d'`identity` « done » pour l'aller, la carte offre « ↩ Ask
  entra_enable_principal », qui dépose `verb="entra_enable_principal"` sur la même proposition, sans geste
  de l'opérateur.
- **Un déploiement en lecture seule** (IR1cp, #1825 ; tranché A par Jonathan le 07/12, Q4). Le bandeau y dit
  « Glorfindel detects and recommends; nothing is executed » ; IR1ce laissait pourtant le bouton actif (la
  console n'écrit rien sur Azure, `identity` a ses propres droits, derrière son propre interrupteur). Depuis
  IR1cp, sous `GLORFINDEL_READ_ONLY` (lu comme le connecteur et le bandeau le lisent), aucun clic ne mène à
  une écriture dans Entra ID : la vue de la carte porte `read_only` (« read-only deployment: nothing is
  executed »), la page grise l'aller et le retour, cette raison au survol, et la dit au-dessus des boutons ; le
  serveur refuse la demande en premier, avant de lire la carte et avant tout dépôt. Hors lecture seule, rien
  ne change. **Limite** : `identity`, lui, ne lit pas ce drapeau (il n'est pas dans son environnement,
  `docker-compose.yml`) ; c'est la console, seule à déposer, qui ne dépose plus. Une demande déposée avant le
  passage en lecture seule vit encore sa vie (15 min) et peut être prise.
- **Les refus de la console**, tout de suite, la raison dite par le serveur et montrée telle quelle :
  la lecture seule, l'interrupteur éteint, une carte qui n'attend pas (ou pas d'identité), une proposition que la carte ne
  porte pas, un verbe qu'elle ne propose pas, **une demande de la carte qui attend déjà, quels que soient sa
  proposition et son verbe** (son reçu d'abord), un verbe déjà pris sur la carte (`card_rate`), un retour
  sans reçu lu de son aller fait sur la carte (quand les reçus se lisent : « no receipt of identity read saying
  entra_disable_principal done on this card », ci-dessous). **Le débit de la carte se compte par
  carte**, comme l'exécutant le compte (son registre, l'option C de Jonathan du 04/12 : un verbe par carte,
  un par heure) : un aller pris sur une proposition de la carte refuse l'aller de toute autre proposition de
  la même carte ; le retour, à part, une fois par proposition. **Pris**, comme le registre le tient
  (constat A de la relecture r2, `TAKEN_FAILED`, lu dans `glorfindel/identity_executor.py`) : le reçu dit
  `done` (`_run`, après `register.claim`), ou `failed` de code `write_failed` (l'écriture dans Graph a
  échoué après la prise : Graph a pu agir, le verbe reste pris) ou `interrupted` (`recover`, au démarrage
  suivant : un reçu resté `received`). Un `interrupted` peut venir d'une coupure d'avant la prise : la
  console le compte quand même, plus stricte là où elle ne peut pas trancher, et le reçu demande de vérifier
  le principal à la main. **Un reçu nomme la carte et le verbe de sa demande une fois celle-ci vérifiée**
  (IR1cn, ci-dessus : `received` réécrit, `interrupted` lu dans l'entrée du registre de son jugement) : la
  console le rattache à cette carte seule, sa demande partie ou non. **Un reçu sans carte** — `received`
  écrit d'abord, avant la vérification ; `interrupted` d'une demande coupée avant d'être vérifiée ; un reçu
  d'un `identity` d'avant IR1cn — se rattache à sa demande par l'id de la demande (constat 1 de la relecture
  r3) — signé dans le reçu, lié au nom de son fichier, aléatoire et unique —, et la console compte le verbe
  de la demande ; un reçu sans carte ne se dit jamais seul. **Limite** : un reçu sans carte dont la demande
  est balayée (au bout d'une heure) avant le redémarrage d'`identity` ne se rattache à rien ; la carte rend
  alors le bouton, et le clic est jugé par `identity` (son registre, `claim` sous verrou). Ne prennent rien : tout `refused` (les débits `card_rate` et `tenant_rate`,
  `proposal_consumed`, l'interrupteur, `register_unavailable`… : aucune entrée écrite au registre) et un
  `failed` sans code (une exception pendant le jugement, « nothing done »). La console le dit plus tôt,
  d'après les reçus ; sans eux, l'exécutant le refuse. **Où elle diffère encore** : l'exécutant efface un
  reçu deux heures après sa dernière écriture, sa demande partie (`RECEIPT_KEEP_S` ; la demande, balayée au
  bout d'une heure) ; un reçu `done`, depuis IR1cq (ci-dessous), 30 jours, autant que son registre garde le
  verbe pris (`KEEP_DAYS`). Passé ce délai, **ni
  l'aller ni le retour ne sont plus offerts d'ici pour ce qui est fait** : la carte (sa proposition vit 24 h,
  `PROPOSAL_MAX_AGE_S`) rend l'aller, et ce clic ne mène qu'à un refus d'`identity` (`card_rate` ou
  `proposal_consumed`, son reçu dit sur la carte) ; le retour n'est plus offert, et demandé, la console le
  refuse avec une raison vraie : « no receipt of identity read saying entra_disable_principal done on this
  card: the way back is not asked from here — if identity disabled the principal (its receipt done goes 30
  days after its writing, as its register forgets the verb; any other, two hours after, once its request is
  gone), a human checks it and enables it again by hand in the test tenant » — vraie aussi quand un reçu de l'aller se lit sans dire `done` (constat 1 de la
  relecture r4 d'IR1ce). Le retour
  est alors un **geste humain** : aucune commande du poste ne le dépose (`make identity-act` signe
  l'approbation d'un aller lourd). Avant IR1cq, cette section disait que l'exécutant, lui, l'accepterait (son
  registre, `PROPOSAL_MAX_AGE_S` ne bornant que l'aller) : **c'était faux** (relecture r1 d'IR1cq, constat 1).
  L'exécutant relit la preuve pour le retour comme pour l'aller (`_guards`, garde 6), sur
  `identity_queue.EVIDENCE_DAYS` jours (3, le `timespan` `P3D` de `identity_evidence.py`, qui lit cette
  constante) ; au-delà, il refuse `evidence_mismatch`, dans `CRITICAL`, et ouvre une carte « queue_tampered »
  fausse. Il exige aussi, par son registre, que Graph ait dit l'aller tenu (`undone_by_me` : `held is True`,
  sinon `nothing_to_undo`). L'idée retenue reste de garder les reçus `done` tant que l'entrée du registre est
  une suite possible. **C'est fait par IR1cq** (#1827, tranché A par Jonathan le 07/12, Q6) : le
  balayage d'`identity` garde un reçu `done` 30 jours (`DONE_KEEP_S`, tiré de `KEEP_DAYS` du registre : une
  seule constante), sa demande partie, et le reste deux heures (`refused`, `failed` — `interrupted` et
  `write_failed` compris —, `received`) ; il lit l'état du reçu sous la clé d'`identity` (`identity_receipts.said`,
  une fois par version du fichier) : un reçu illisible ou d'une autre clé part à deux heures. La console lit
  autant de reçus que la watch, les plus récents d'abord (`identity_receipts.READ_MAX`, 2000). **Le retour n'est
  offert que tant qu'`identity` relit la preuve** (relecture r1, constats 1 et 2) : la console borne l'offre à
  l'heure de la ligne que nomme la proposition plus `EVIDENCE_DAYS` jours, moins une heure
  (`EVIDENCE_MARGIN_S` : la vie d'une demande, 15 min, puis la lecture d'`identity` ; les horloges). L'heure de
  la ligne est celle de la carte (`identity_plan.event_at`, son `TimeGenerated`, ce que compte la fenêtre de
  l'espace de travail : la plus juste), jamais plus tard que l'`issued_at` signé de la proposition (la ligne le
  précède : un champ de la carte ne rallonge pas l'offre) ; illisible, l'`issued_at` moins la fenêtre de la
  règle (une heure, `EVIDENCE_LEAD_S`). Au-delà, la carte le dit à la place du bouton, et le serveur refuse avec
  la même raison : « the evidence is no longer read by identity (its line older than 3 days, less 60 minutes):
  enabling the principal again is a human's gesture, by hand in the test tenant ». Un reçu `done` qui ne dit
  pas `held: true` n'offre pas le retour non plus : « Graph never said the principal disabled after identity's
  verb: a human checks it and enables it again by hand in the test tenant ». Le reçu gardé 30 jours sert donc
  au compte de la carte (l'aller pris, un par carte) et à la raison dite ; le retour lui-même s'offre 3 jours au
  plus. Ne plus relire la preuve au retour, ou élargir le `timespan`, sont des décisions de sûreté qui ne sont
  pas prises. Mutants M3831–M3833. Le reçu parti (30 jours), la console le dit (ci-dessus). **La borne** :
  aux débits d'`identity`, un verbe par heure pour tout le tenant, retour compris (`PER_HOUR`), font au plus
  721 reçus `done` en 30 jours ; six demandes par minute (`RATE_PER_MIN`) du seul service qui demande un verbe
  (la console ; le bot n'en demande aucun), un reçu chacune gardé deux heures, 720 : 1441, sous les 2000 que
  lit la watch d'IR1d (au-delà, toute écriture d'`identity` devient une carte, le sens du doute). Un test le
  tient, compté comme la watch compte (`tests/unit/test_identity_executor.py`). **Limite** : une demande
  refusée pour le débit (`rate_limited`) reçoit aussi son reçu ; une console qui déposerait au-delà de six par
  minute pendant deux heures dépasserait la borne, comme avant IR1cq (la marge est passée d'environ 1280 à 560
  reçus) : les écritures d'`identity` deviendraient alors des cartes, jamais l'inverse. Le registre élague ses
  entrées par l'heure de leur `claim`, le balayage un reçu par sa dernière écriture (après l'écriture dans Graph
  et sa relecture) : le registre peut oublier le verbe avant que le reçu `done` ne parte, jusqu'aux délais de
  Graph (constat 3) — sans effet sur le retour, borné bien avant par la preuve. Mutants M2535–M2537
  (`scripts/mutants/IR1cq.py`). Un `received` resté passé la vie de la demande (`identity` coupée pendant le
  jugement, pas encore redémarrée) se montre sans tenir la carte : un clic ne mène qu'au refus d'`identity`
  (`claim` sous verrou). L'exécutant reste l'autorité.
  **Le débit du tenant** (un verbe par heure, retour compris) reste à `identity` : un second clic
  dans l'heure dépose, et le reçu `refused`/`tenant_rate` dit sur la carte, avec sa raison, quand le verbe
  suivant peut partir. La console ne tient pas son propre compte de l'heure : il divergerait de celui de
  l'exécuteur (l'heure du dépôt n'est pas celle de l'exécution, et une demande refusée pour un geste absent
  ne compte pas).
- **Les reçus**, lus en lecture seule (`runs/identity/`, monté dans la console par `docker-compose.yml`) et
  crus seulement sous la clé publique d'`identity` épinglée, `EREGION_IDENTITY_KEY` (les 2000 plus récents,
  `identity_receipts.READ_MAX`, autant que la watch en lit — 256 avant IR1cq —, chaque version vérifiée une
  fois). Vide : la carte dit qu'elle ne lit aucun reçu. Une demande passée sa vie
  sans reçu est dite « not_taken ». La même clé, la même lecture (`identity_receipts.pinned_key`) : la watch
  l'épingle aussi depuis IR1d (§9.17), pour tenir chaque écriture d'`identity` face à son reçu. `host_env.py
  --check` refuse une clé que ni la watch ni la console ne liraient (« identity's receipts would be believed
  by no reader ») et, l'interrupteur allumé, dit une clé vide sans refuser : chaque écriture d'`identity` une
  carte critique à la watch, aucun reçu lu à la console ; sa ligne, `make imladris-identity-key`.
- **Une carte résolue** (acquittée, fermée, remplacée, expirée, disparue) ne laisse aucune demande :
  `identity_queue.withdraw_cards` retire ses demandes, et l'approbation de l'opérateur posée à côté, à
  l'acquittement par la console, à chaque lecture de l'état de la page, et toutes les 10 s tant que la
  console tourne avec l'interrupteur. `identity` refuse aussi une carte qui n'attend plus (IR1cf). Une carte
  absente de la photo des cartes en attente ne perd ses demandes que si le magasin, relu une fois les
  demandes listées, dit qu'elle n'attend plus : une carte née après la photo garde la demande déposée
  depuis. Une demande qui ne se retire pas (un droit, un disque) est journalisée, les suivantes se retirent ;
  des cartes illisibles ne retirent plus rien.
- **Le balayage des demandes expirées** est déjà fait par IR1cf : `deposit` appelle `sweep_requests` (au plus
  `SCAN_MAX` entrées, 4096) avant d'écrire.
- **Rien du dehors écrit brut** (#254, #257) : le nom du principal, le code et la raison d'un reçu passent par
  `_attr` ; le bouton nomme son action (`askIdentity`), aucun gestionnaire en ligne.
- **Ses répertoires** : `runs/identity` est créé à l'opérateur par `runs_layout migrate` (`identity` est un
  écrivain de `runs/`, SEC18), que `deploy.sh` lance avant `docker compose up` sur Imladris et
  `make glorfindel-start` sur un poste ; `runs/console/identity`, par `identity_host.sh` ou par le premier
  dépôt de la console. **Une limite déjà connue**, la même que pour `runs/restore` : `make glorfindel-ui` ne
  lance pas `runs-migrate` ; sur un `runs/` jamais migré, Docker y créerait `runs/identity`, le répertoire
  monté, à root.

Les tests d'IR1ce : `tests/unit/test_console_identity_requests.py` (les reçus `received` et `interrupted`
produits par l'exécutant lui-même, le `World` de `tests/unit/test_identity_executor.py`) ; les mutants
M9907–M9914 et, après les relectures r1, r2 et r3, M9947–M9950, M9983–M9984, M9999, M9970 et M9865–M9866
(`scripts/mutants/IR1ce.py`).

### 9.15 Ce qu'IR1cg a précisé (#1509, 02/12)

Le lecteur de la watch (§9.3, Q9.7), écrit dans `glorfindel/providers/azure/dir_reader.py`. Aucun choix de
produit : des noms, et ce que « Application.Read.All seul » veut dire dans un jeton.

- **Le nom de la classe.** `CertificateCredential` d'`azure.identity` (le §9.3 et le §9.7 le nomment
  désormais ainsi ; `ClientCertificateCredential` est le nom des SDK d'autres langages, et
  `identity_contract.py`, IR1b, le prend déjà). Le lecteur le prend avec le tenant de test, son client id
  et le chemin de son certificat ; jamais `DefaultAzureCredential`.
- **Ce que le SDK lit encore de l'environnement** (azure-identity 1.26, `MsalCredential`, lu dans son
  code) : l'autorité, prise dans `AZURE_AUTHORITY_HOST` quand aucune n'est donnée — le lecteur l'épingle à
  celle du cloud public (`login.microsoftonline.com`), celle de `graph.microsoft.com` ; un service de jetons
  régional, pris dans `AZURE_REGIONAL_AUTHORITY_NAME`, sans argument pour le défaire — posée, le lecteur ne
  demande aucun jeton, et le dit. (Le §9.16 l'a complété : `MSAL_FORCE_REGION` aussi, la valeur vide aussi,
  et la région coupée sur le credential construit.)
- **Le tenant de la carte.** `dir_tenant` (`graph.TEST_TENANT`, le backend dédié d'IR1ca) et lui seul :
  `graph.reader_for` rend le lecteur du tenant de test pour lui, celui de la watch pour « », aucun pour un
  autre nom.
- **Ses variables**, celles qu'IR1ci donne à la watch : `EREGION_DIR_READER_CLIENT_ID`,
  `EREGION_DIR_READER_CERTIFICATE` (défaut `/root/.eregion/dir-reader/reader.pem`, le chemin que le compose
  monte), et les deux tenants, lus par `identity_tenant.tenants` (IR1cb : les mêmes refus, sans
  l'abonnement ni le groupe, que le lecteur ne lit pas). Non configuré : il ne lit rien, la raison dite.
- **Son jeton, relu avant chaque lecture**, chaque page d'une liste comprise : jamais une décision gardée
  d'un GET à l'autre. Celui d'une application (aucun `scp`, même vide), du tenant de test (`tid`), du
  lecteur (un seul client id : `appid` en v1, `azp` en v2, celui que sa version nomme ; deux qui diffèrent,
  refusé), dont `roles` ne porte qu'`Application.Read.All`, et dont `wids` ne
  porte aucun rôle d'annuaire hors celui que toute application porte (`APP_DEFAULT_WIDS`, mesuré par
  IDI1s). Sinon : « unreadable », la raison dite. À mesurer en IR1e : la forme du jeton d'application de
  Graph (`appid`, `roles`, `wids`), comme pour `identity` (H-m).
- **La pagination.** Le lecteur reprend `GraphReader.list`, et avec elle la fin d'une liste de PGN1 (#1501,
  `eregion_core/next_link.py`) : un `@odata.nextLink` absent, `null` ou `""` finit la liste ; toute autre
  valeur qui n'est pas un texte rend la lecture illisible, jamais « la fin ».
- **Le principal disparu, sur le tenant de test.** Verify y vérifie l'acte : « held » sur `accountEnabled:
  false` relu, rien de moins. Un 404 y est « unreadable », la raison dite : un principal supprimé se
  restaure 30 jours (comme une application et ses identifiants, que `_federated_gone` lit déjà ainsi), et il
  revient actif. Sur le tenant de la watch, la lecture d'IR1a reste : un objet disparu y est « held ».
- **La carte écrite avant IR1ca.** Son plan ne dit pas son tenant, et rien d'autre sur elle ne le dit : le
  backend de sa règle aujourd'hui n'est pas celui qu'elle avait (une règle passée d'un workspace à l'autre
  sous le même nom). Verify ne lit Graph pour elle dans aucun tenant : « unreadable », la raison dite.
  `dedicated_backends.tenant_of_rule`, qui la devinait, est retiré.

Les tests : `tests/unit/test_dir_reader.py` (un faux certificat, une fausse session HTTP sur un faux Graph) ;
les mutants M9197–M9208 et M9238–M9243 (`scripts/mutants/IR1cg.py`).

### 9.16 L'autorité des exécuteurs par certificat (CERT2, #1531, 02/12 ; corrigé deux fois le 03/12)

Ce que le §9.15 dit du lecteur valait pour lui seul : les deux exécuteurs par certificat prenaient encore
l'autorité d'`AZURE_AUTHORITY_HOST` et le service de jetons régional d'`AZURE_REGIONAL_AUTHORITY_NAME`
(la limite connue 2 de la relecture d'IR1cg). CERT2 leur donne la même garde, écrite une fois :
`glorfindel/providers/azure/authority.py`, que le lecteur lit aussi désormais.

- **L'autorité épinglée.** `AUTHORITY`, celle du cloud public (`login.microsoftonline.com`), donnée à
  chaque credential : `identity` (`identity_contract.executor_credential`, son certificat) et `restore`
  (`connector.explicit_credential`, son certificat ; son secret client est retiré depuis, CERT3). Une
  `AZURE_AUTHORITY_HOST` posée sur un autre cloud ne déplace plus la demande des métadonnées (la
  découverte), d'où MSAL tire ensuite l'adresse de la demande de jeton.
- **Ce que CERT2 garantit, et ce qu'il ne garantit pas** (la seconde relecture croisée du 03/12). Il
  garantit deux choses : l'autorité de la découverte épinglée (les métadonnées demandées à
  `login.microsoftonline.com`) et la région coupée. Le POST de la demande de jeton, MSAL l'envoie au
  `token_endpoint` que ces métadonnées donnent : elles sont crues telles que le TLS vers
  `login.microsoftonline.com` les livre. Des métadonnées altérées enverraient le POST ailleurs (un test le
  montre, en mémoire) ; il y faudrait un TLS compromis vers l'autorité, hors du modèle de menace. Aucune
  garde dans le transport : si une garde y vient, ce test échoue, et cette page change avec lui.
- **Deux réglages régionaux, pas un.** azure-identity 1.26 lit `AZURE_REGIONAL_AUTHORITY_NAME` quand il
  construit le credential et la passe à MSAL comme `azure_region` (None quand elle est absente) ; MSAL
  1.39, recevant None, lit **`MSAL_FORCE_REGION`** lui-même, au premier jeton, et demande le jeton à
  `<région>.login.microsoft.com`. Aucun argument d'azure-identity ne défait l'un ou l'autre. La relecture
  croisée du 03/12 l'a montré, et un test l'a prouvé avant le correctif : avec `MSAL_FORCE_REGION` posée,
  les quatre chemins d'alors (restore par certificat, restore par secret — retiré depuis, CERT3 —, `identity`,
  le lecteur) envoyaient leur demande de jeton à `westus.login.microsoft.com`.
- **Refusés par leur présence.** L'une ou l'autre variable présente — dans le processus, ou dans
  l'environnement passé à l'exécuteur —, **une valeur vide comprise** (azure-identity garde `''`, que MSAL
  refuse seulement au premier jeton, comme « Invalid azure_region », sans nommer la variable) : aucun
  credential n'est construit, aucun jeton demandé, la variable nommée, jamais sa valeur. `identity` :
  `identity_contract.check` et `start` (et `glorfindel identity-contract`) rendent un contrat passif
  (`contract_unreadable`) ; le service `identity` du compose ne rendra ce verdict qu'une fois son exécuteur
  raccordé (IR1cf, `glorfindel.identity_executor` n'existe pas encore). `restore` : refuse de démarrer
  (`startup_refusal`) ; posée après un démarrage accepté, elle est refusée au second contrôle, juste avant
  le constructeur de son credential (`explicit_credential`), et l'exécuteur sort avec les mêmes mots et le
  même code (1), sans traceback ; posée après ce second contrôle, elle n'est plus refusée par son nom, mais
  ne change rien : la région est coupée (`False`). Le lecteur : « unreadable » (`right`), la variable
  nommée, **à la construction de son credential** — dans le processus ou dans l'environnement où il est
  déclaré (`reader(env)`) ; avant, une valeur vide donnait « its token unavailable
  (ClientAuthenticationError) ». Une fois son credential construit, une variable posée ensuite (au jeton
  suivant, à un renouvellement) ne donne aucun refus nommé : la demande reste centrale, la région coupée.
- **La région coupée au point d'acquisition** (`central_only`). Sur chaque credential construit, avant son
  premier jeton, ce qu'azure-identity passe à MSAL comme `azure_region` (son `_regional_authority`) est mis
  à `False` : la valeur que MSAL lit comme « l'utilisateur refuse ESTS-R », qui court-circuite
  `MSAL_FORCE_REGION` et toute détection de région. Une variable posée entre la garde et la construction
  (un autre fil), ou après, ne change plus rien. azure-identity 1.26 n'expose pas ce réglage : c'est un
  attribut privé, d'où deux verrous. Si le credential ne le tient plus, ou a déjà construit une
  application MSAL — l'ordinaire ou celle de CAE (`_client_applications`, `_cae_client_applications`),
  chacune gardée en cache avec la région de sa construction, que le réglage ne rejoint plus —, il est
  refusé et fermé, jamais publié (les deux caches doivent exister, et être vides) ; et le test du premier jeton (ci-dessous)
  échoue si une montée d'azure-identity renomme ce qu'il transmet — jamais un succès silencieux.
- **Le secret de `restore`, retiré (CERT3, #1557, décision de Jonathan du 03/12).** CERT2 ne le tranchait
  pas ; l'exécuteur de restore prend désormais **son certificat seul**, comme `identity`. Un secret client
  posé seul, sans certificat : il refuse de démarrer, nomme le certificat attendu et dit que le secret n'est
  plus accepté, sans en recopier la valeur ; aucun credential construit. Posé à côté du certificat : le
  certificat seul sert, le secret n'est pas même lu pour construire (un refus aurait fait dépendre le
  démarrage d'une variable qu'il n'utilise pas, et qu'un poste peut porter pour une autre paire) ; le
  compose ne le passe plus au conteneur `restore`. Pourquoi : un secret est un identifiant au porteur, de
  longue durée, qui se copie ; le Terraform d'Imladris n'en crée jamais (`restore_executor.tf`), la clé du
  certificat est tirée sur l'hôte. Passer de l'un à l'autre, avant de monter (`docs/operations.md`,
  « L'exécuteur de restore ») : la clé tirée sur l'hôte qui lance le service, privée par construction, et sa
  partie publique posée (un principal géré à la main la reçoit sur son application existante : même client
  ID, mêmes droits) ; ses variables posées là où son compose les lit (sur Imladris, `host.env`, TOT1) ; le service
  recréé. Son démarrage prouve le fichier lu et bien formé, pas qu'Entra accepte le certificat : aucun jeton
  n'est demandé au démarrage ; sans le secret du code posé, aucun restore n'en demande non plus
  (`second_factor_refusal` refuse chaque demande avant le job) : l'acceptation ne se voit que par une demande de jeton
  explicite, tapée depuis le dépôt du compose, sur l'hôte qui lance le service (le geste dit dans
  `docs/operations.md`), et par un restore seulement avec le secret du code posé et un code juste (TOT1).
  L'ancien secret se révoque : l'exécuteur ne le lit plus. Sous le compose, un
  `EREGION_RESTORE_AZURE_CLIENT_SECRET` resté là où il lit ses variables n'est plus transmis : le refus
  nomme le certificat manquant, sans la fin « no longer accepted », qui ne paraît que si
  `AZURE_CLIENT_SECRET` atteint le processus (un lancement hors du compose). Mutants M9418–M9421,
  M9434–M9435, M9446–M9448 et M9454–M9457 (`scripts/mutants/CERT3.py`). Le bloc qui tire la clé ne
  tourne que seul : un verrou `flock` sur son répertoire, l'exécutable du PATH appelé par `command`, pris
  avant ses noms neufs et rendu à toute sortie (CERT4, #1564 ; M9458–M9461 et M9467–M9471,
  `scripts/mutants/CERT4.py`).
- `identity` ne reçoit aucune variable `AZURE_*` ni `MSAL_*` du compose (IR1ci) : la garde vaut pour ce
  qui viendrait d'ailleurs (l'image, un changement du compose).

Les tests, ce que chacun vérifie :
- `tests/unit/test_token_region.py` : pour les quatre chemins, les vraies classes du SDK (aucun nom
  remplacé), un certificat jetable, le **premier jeton** demandé par un transport HTTP en mémoire (aucune
  socket), `REGION_NAME` posée pour qu'IMDS ne soit jamais sondé : les métadonnées sont demandées à
  `login.microsoftonline.com` et **tous les POST d'acquisition** y partent (l'oracle les compte tous, pas
  seulement ceux dont le chemin finit par `/token`), sans réglage régional, avec `MSAL_FORCE_REGION` posée au moment où MSAL
  construit son application, et avec `AZURE_REGIONAL_AUTHORITY_NAME` posée au moment où azure-identity
  construit le credential (après la garde) ; l'une ou l'autre présente avant (`westus`, `tryautodetect`,
  vide) : refus nommé, aucune requête. Le lecteur déclaré dans un environnement qui porte l'une ou l'autre
  (vide compris), le processus propre : `Unreadable(kind="right")`, aucune requête. Des métadonnées
  altérées en mémoire : la découverte reste centrale, le POST suit leur `token_endpoint` (la borne
  ci-dessus). Un vrai `ClientSecretCredential` dont le premier jeton est demandé avec CAE : `central_only`
  le refuse. Et `central_only` sur un credential qui ne tient plus l'attribut, ou l'un des deux caches :
  refusé, fermé.
- `tests/unit/test_restore_executor.py` et `tests/unit/test_identity_contract.py` construisent les vraies
  classes avec `AZURE_AUTHORITY_HOST` posée sur un autre cloud (`_authority` reste celle du cloud public,
  `_regional_authority` vaut `False`), sans demander de jeton ; leurs tests de refus remplacent les
  classes par des sentinelles qui enregistrent toute construction (aucune), pour les deux variables, la
  valeur vide comprise, dans le processus ou l'environnement donné ; `restore_executor.main` refusant
  après un démarrage accepté par la vraie première garde (IMDS simulé), la variable posée entre les deux
  gardes : les mêmes mots et le même code qu'un refus au démarrage. `tests/unit/test_dir_reader.py` : le refus du lecteur, la variable nommée.
- Les mutants M9381–M9386, M9390–M9395 et M9411–M9413 (`scripts/mutants/CERT2.py`, chacun dit ce qui le
  prend).

### 9.17 `identity` surveillé : ce qu'IR1d a retenu (#1651, 05/12)

**La règle** : une écriture d'Entra sous l'identité d'`identity` sans son reçu ouvre une carte critique,
décidée par le code, jamais par le modèle ; dans le doute, la carte s'ouvre. Une écriture avec son reçu
juste ne dit rien. Cette promesse ne vaut que pour les lignes que la requête rend : ce qui reste muet est dit
plus bas, sans détour (« Ce qui reste, dit »).

**Ce qui lit** : la règle du banc `entra-identity-write-dir-tenant` (`infra/glorfindel-host/client_rules.bench.yaml`,
backend dédié `dir_tenant` : le workspace d'audit du tenant de test, lu par Lighthouse ; sans ce backend, la
règle est désactivée, TEN3). Toutes les 2 minutes, elle lit l'heure passée d'`AuditLogs` et ne filtre que
ceci :
- `TimeGenerated > ago(1h)` et `Result =~ "success"` ;
- un acteur application : son `appId` (`ActorAppId`) **ou** l'identifiant d'objet de son principal
  (`servicePrincipalId`, `ActorId`) est dit ; Entra peut ne journaliser que le second, et une telle ligne reste
  (relecture r1) ;
- **aucun filtre d'opération** : chaque écriture réussie d'une application est lue, « Update service
  principal » comme « Update application » ou un identifiant ajouté ;
- une ligne par cible (`mv-apply` sur `TargetResources`), puis une par `CorrelationId` et `TargetId`
  (`arg_max(TimeGenerated, *)`), avec sa cible (`TargetId`) et ses propriétés écrites (`ModifiedProperties`,
  lues par le code, jamais par la requête).

Le filtre de l'acteur est dans le code : le RulePoller tend les lignes à `AzureEntraDetector.judge_writes`
(`glorfindel/providers/azure/entra_receipts.py`, `judge`) avant tout routage, comme MID1 (`set_aside`).

**Ce qui est jugé, ligne par ligne** :

| La ligne | Ce qu'elle devient |
|---|---|
| l'application d'`identity` absente ou pas un GUID (`EREGION_IDENTITY_EXECUTOR_CLIENT_ID`) | chaque ligne une carte : de qui est l'écriture ne peut se dire ; dit dans le statut de la règle à chaque passe, une fois au journal |
| son acteur ne dit pas d'`appId` (son principal seul, `ActorId`) | une carte : de qui est l'écriture ne peut se dire (r1). Le bruit est accepté : le tenant `dir_tenant` est dédié, ses écritures d'application rares |
| son acteur est une autre application (`ActorAppId` ≠ celle d'`identity`, sans casse), et aucun reçu cru ne la couvrirait | écartée, comptée (`aside`) : les autres règles du tenant de test lisent les écritures des autres |
| son acteur est une autre application, mais un reçu cru d'`identity` la couvrirait (même principal, même verbe, `done`, dans sa fenêtre) | une carte (r1, l'écho) : l'identifiant configuré n'est sans doute pas l'`appId` d'`identity` (un identifiant d'objet mis à sa place) ; la raison le dit |
| d'`identity`, **un** reçu la couvre | rien (`matched`) |
| d'`identity`, sans reçu qui la couvre | marquée `GlorfindelUnreceipted`, sa raison en mots : une carte **critique** (`_grave`), de type `executor_write`, que `entra_plan` ne connaît pas — un plan sans verbe, la décision du code (`_identity_decision`), sans modèle (`cards`) |

Une écriture d'`identity` qui n'écrit pas `AccountEnabled` (« Update application » sous son identité, un
identifiant ajouté à une application) fait une carte ici aussi, et C2 (`entra-credential-added`) la lit de son
côté.

**Un reçu couvre une écriture** quand tout tient : il est lu par la seule vérification d'IR1cf
(`eregion_core/identity_receipts.said`, jamais une seconde), avec la clé d'`identity` que la watch épingle
(`EREGION_IDENTITY_KEY`, jamais chez `identity` lui-même) ; son état est `done` ; sa cible est le `TargetId` de
la ligne (sans casse) ; son verbe est celui que dit la nouvelle valeur d'`AccountEnabled` (`false` :
`entra_disable_principal`, `true` : `entra_enable_principal` ; exactement une telle propriété dans la ligne) ;
l'écriture est journalisée au plus 5 minutes avant la signature du reçu et au plus 2 minutes après
(`BEFORE_S`, `AFTER_S` : l'écriture, sa relecture et la signature, puis deux horloges, celle d'Entra et celle
d'Imladris) ; et il ne couvre aucune autre écriture. **Un reçu pour une écriture** : la liaison
(reçu → ligne) est gardée 6 h dans le statut de la règle (`bound`), au-delà de la fenêtre de la règle (1 h). Un
reçu `done` vit plus longtemps depuis IR1cq (30 jours) : passé sa fenêtre (`BEFORE_S`, `AFTER_S`), il ne couvre
de toute façon aucune écriture journalisée plus tard.

**Où se lisent les reçus** : sous le `runs_dir` de la watch (`runs/identity/`, monté en lecture seule), comme
`runs_channel` et le démarrage, jamais sous le répertoire courant (r1 : `Rules` le passe au RulePoller, qui le
passe à `judge`).

**Dans le doute, la carte s'ouvre** : aucun reçu ; un reçu d'une autre clé, retouché, illisible ; d'un autre
verbe ; d'un autre principal ; hors de sa fenêtre ; pas `done` (refusé, échoué, reçu) ; déjà lié à une autre
écriture ; une écriture d'`identity` qui n'est pas `AccountEnabled` ; son heure ou ses propriétés illisibles
(au-delà de 16 Ko) ; la clé d'`identity` absente ou mal formée ; le répertoire des reçus illisible, ou plus de
2000 reçus. La raison de la carte le dit, et combien de reçus n'ont pas été crus.

**Compté une fois** : la règle relit l'heure à chaque passe ; une ligne déjà jugée (`seen`, gardé 6 h, les
1000 plus récentes) n'est plus comptée, et sa carte ne part qu'une fois (la déduplication du RulePoller).
Les comptes (`executor_receipts_matched`, `_cards`, `_aside`, le problème de configuration) sont dans
`rule_status.json` et `status_snapshot` ; la console ne les montre pas encore.

**Les montages et la clé** : la watch monte `runs/identity/` en lecture seule (`docker-compose.yml`) et reçoit
`EREGION_IDENTITY_KEY` ; elle n'a ni la clé privée d'`identity` ni son certificat. `runs/identity/` est créé
par `deploy.sh` avant `compose up` (`runs_layout migrate runs` : `identity` est dans ses `WRITERS`) et par
`identity_host.sh` : aucun geste à part. La ligne à épingler, la moitié publique seule, se lit par
`make imladris-identity-key` (dans le conteneur d'`identity` sur Imladris, `python -m
eregion_core.identity_receipts public`) ; `identity` la dit aussi dans son journal à chaque démarrage. Le mode
opératoire : `docs/operations.md`.

**Ce qui reste, dit** :
- **Ce que la requête ne rend pas reste muet** : une écriture dont `TargetResources` est vide (`mv-apply` ne
  rend aucune ligne) ; une seconde écriture de même `CorrelationId` et même `TargetId`, réduite par `arg_max`
  à la plus récente ; une ligne ingérée plus d'une heure après son `TimeGenerated` (la règle ne relit que
  l'heure passée ; le reçu, lui, est balayé après 2 h) ; une écriture refusée par Entra (la règle garde les succès) ;
  un acteur qui ne dit ni `appId` ni `servicePrincipalId`, ou qui agit comme utilisateur (`InitiatedBy.user`),
  écarté par la requête (`identity` agit en application seule, par son certificat).
- **Un client id faux** : bien formé mais pas celui d'`identity`, il écarte les écritures d'`identity` comme
  celles d'une autre. L'écho les rattrape dès qu'un reçu cru en couvre une (une carte, la raison dite) ;
  une écriture d'`identity` sans aucun reçu, elle, reste écartée tant que l'identifiant n'est pas corrigé. La
  mesure d'IR1e (H-k) lit l'`appId` réel. L'écho ouvre aussi une carte quand une autre application écrit le
  même verbe sur le même principal dans la fenêtre d'un reçu : du bruit, accepté (dans le doute).
- **Un acteur sans `appId`** : si Entra journalise les écritures d'`identity` par son principal seul (H-k,
  mesuré à IR1e), chacune fait une carte, reçu ou non : du bruit, jamais un silence. Écarter une telle ligne
  demanderait l'identifiant d'objet d'`identity` configuré, un ajout au registre (`docs/design/identites.md`)
  laissé à une suite si la mesure le demande.
- **La course d'un reçu encore `received`** : si une passe lit l'écriture avant qu'`identity` n'ait signé son
  reçu `done` (l'ingestion d'`AuditLogs` prend d'ordinaire plusieurs minutes, l'écriture et sa relecture
  quelques secondes), la ligne fait une carte, et elle reste : sa carte part une fois, la ligne est comptée.
- **Un retry du SDK** sous un autre `CorrelationId` : deux lignes pour un reçu ; la seconde fait une carte.
- **Un `rule_status.json` illisible au démarrage** efface les liaisons (`bound`) : un reçu déjà lié pourrait
  alors couvrir une seconde écriture de même principal et même verbe dans sa fenêtre de 7 minutes
  (`BEFORE_S` + `AFTER_S`).
- **root sur Imladris** tient la clé d'`identity` : il peut signer un reçu qui couvre son écriture (§9.3). La
  carte prend le certificat utilisé hors d'Imladris, ou par qui ne connaît pas Eregion.
- **La forme de la ligne** (`ModifiedProperties` et la valeur d'`AccountEnabled`, sous l'identité
  d'`identity`) est l'hypothèse H-k (§9.9), mesurée au banc à IR1e ; si elle diffère, chaque écriture
  d'`identity` est une carte.
- Une autre propriété écrite dans la même ligne n'est pas lue : seule la nouvelle valeur d'`AccountEnabled`
  décide du verbe.
- Le `CorrelationId` de l'écriture n'est pas encore rapproché du reçu : le reçu ne le porte pas.

Tests : `tests/unit/test_entra_receipts.py` (le juge seul, puis le RulePoller réel jusqu'à la décision ; la
requête du banc ; la ligne de la clé) et `tests/unit/test_identity_place.py` (`make imladris-identity-key`) ;
mutants M9901–M9906 et M9941–M9946 (`scripts/mutants/IR1d.py`).
