# shellcheck shell=bash
# Where backups go (ADR #547): on this host or in the cluster, or also to S3-compatible storage
# (AWS S3, Cloudflare R2, Backblaze B2, MinIO, SeaweedFS). With a managed database, its provider
# backs it up and nothing here does.

backup::ask() {
  if [ "${CFG[db]}" = managed ]; then
    [ "${CFG[backup]:-provider}" = provider ] || ui::warn "--backup ${CFG[backup]}: a managed database is backed up by its provider"
    CFG[backup]=provider
    return 0
  fi
  local here="On this host's disk (a copy elsewhere is up to you)"
  [ "${CFG[mode]}" = compose ] || here="None off the cluster: the database's volumes only (no point-in-time recovery)"
  ui::choose backup "Where do backups go?" "$([ "${CFG[mode]}" = kubernetes ] && echo s3 || echo local)" \
    "local|$here" \
    "s3|To S3-compatible storage: AWS S3, Cloudflare R2, Backblaze B2, MinIO"
  if [ "${CFG[backup]}" != s3 ]; then
    [ "${CFG[mode]}" = compose ] || ui::warn "no backup leaves this cluster: a lost disk loses the data"
    return 0
  fi
  ui::ask s3_bucket "The bucket" ""
  ui::ask s3_prefix "A folder in it" "netcorenoc"
  ui::ask s3_region "Its region" "us-east-1"
  ui::ask s3_endpoint "Its endpoint (empty for AWS; R2: https://<account>.r2.cloudflarestorage.com)" "-"
  [ "${CFG[s3_endpoint]}" = - ] && CFG[s3_endpoint]=""
  [[ ${CFG[s3_bucket]} =~ ^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$ ]] || ui::die "not a bucket name: ${CFG[s3_bucket]}"
}

# backup::keys DIR — the access key pair, each into its own file (from --s3-key-id-file and
# --s3-secret-file, or typed without echo).
backup::keys() {
  ui::secret s3_key_id_file "The access key ID" "$1/s3_access_key_id"
  ui::secret s3_secret_file "The secret access key" "$1/s3_secret_access_key"
}
