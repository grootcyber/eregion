# Remove Eregion

[← Back to the README](../../README.md)

Nothing of Eregion stays behind once these are gone. **First, nothing isolated or blocked**: `glorfindel list` must be empty — release or unblock what it lists (`glorfindel reset <resource_id> --yes`), or the VMs stay in quarantine once Glorfindel is gone.

- **Containers and images**: `make glorfindel-stop`, then `docker rmi eregion-glorfindel eregion-annatar`.
- **Local state**, on each host that ran it: `~/.glorfindel/` (isolation and block state, escalations, the console's token, the approved rules, the discovered assets, and the memory of past decisions, `~/.glorfindel/cycles/`), `~/.annatar/` (the `.bashrc` and the history of Annatar's shell), `~/.eregion/` (the campaign reports' index), `~/.cache/chroma/` (the embedding model) and `runs/` in the clone.
- **On Azure**: the quarantine NSGs Glorfindel created (`nsg-glorfindel-quarantine-<region>`, tagged `managed-by=glorfindel`), once no NIC carries one; the service principals — one per service, and a former shared one if you had it — with their role assignments (`az role assignment list --assignee <appId> --all`, then `az ad sp delete --id <appId>` and `az ad app delete --id <appId>`), then the two custom roles once nothing holds them (`az role definition delete --name "Eregion Glorfindel Response"`, the same for `"Eregion Glorfindel Restore"` and `"Eregion Glorfindel Session Drain"`); a diagnostic setting you added for Glorfindel (Activity Log, Entra ID). The bench and Orodruin, if you built them: `make celebrimbor-down CONFIRM=<instance>`, `make orodruin-down`.
- **Elsewhere**: the Discord bot and webhooks you created for it; your provider's API key.

[← Back to the README](../../README.md)
