{{/*
The site search's Job, as the leader creates it for each run (ADR #558): rendered here, stored as
JSON in a ConfigMap, read by the appliance (NETCORENOC_SEARCH_JOB), which adds the run's number
(its name's suffix, a label and the argument) and a deadline (the budget plus a margin). The pod
runs as the appliance's runtime role, with no Kubernetes token, and prefers a node the leader is
not on, then one the database's primary is not on: the fit's CPU is never the receiver's. Keep it in step with the admission policy in
search-job.yaml, which refuses any other Job from the appliance's account.
*/}}
{{- define "netcorenoc.searchJob" -}}
{{- $search := include "netcorenoc.searchName" . -}}
apiVersion: batch/v1
kind: Job
metadata:
  name: {{ $search }}
  labels:
    {{- include "netcorenoc.labels" . | nindent 4 }}
    app.kubernetes.io/component: search
spec:
  backoffLimit: 0
  ttlSecondsAfterFinished: {{ .Values.search.job.ttlSecondsAfterFinished }}
  template:
    metadata:
      labels:
        app.kubernetes.io/name: {{ .Chart.Name }}
        app.kubernetes.io/instance: {{ .Release.Name }}
        app.kubernetes.io/component: search
    spec:
      restartPolicy: Never
      serviceAccountName: {{ $search }}
      automountServiceAccountToken: false
      enableServiceLinks: false
      terminationGracePeriodSeconds: 30
      securityContext:
        runAsUser: 10001
        runAsGroup: 10001
        fsGroup: 10001
        runAsNonRoot: true
        seccompProfile:
          type: RuntimeDefault
      {{- with .Values.imagePullSecrets }}
      imagePullSecrets:
        {{- toYaml . | nindent 8 }}
      {{- end }}
      affinity:
        podAntiAffinity:
          # Away from the receiver first, then from the database's primary: on three servers the
          # fit gets the one that runs neither.
          preferredDuringSchedulingIgnoredDuringExecution:
            - weight: 100
              podAffinityTerm:
                topologyKey: kubernetes.io/hostname
                labelSelector:
                  matchLabels:
                    {{- include "netcorenoc.leader" . | nindent 20 }}
            {{- if eq .Values.database.mode "cnpg" }}
            - weight: 50
              podAffinityTerm:
                topologyKey: kubernetes.io/hostname
                labelSelector:
                  matchLabels:
                    cnpg.io/cluster: {{ include "netcorenoc.cluster" . }}
                    cnpg.io/instanceRole: primary
            {{- end }}
      {{- with .Values.scheduling.nodeSelector }}
      nodeSelector:
        {{- toYaml . | nindent 8 }}
      {{- end }}
      {{- with .Values.scheduling.tolerations }}
      tolerations:
        {{- toYaml . | nindent 8 }}
      {{- end }}
      containers:
        - name: search
          image: {{ include "netcorenoc.image" . }}
          imagePullPolicy: {{ .Values.image.pullPolicy }}
          securityContext:
            {{- include "netcorenoc.containerSecurity" . | nindent 12 }}
          command: [python, -m, netcorenoc, search, run]
          env:
            {{- include "netcorenoc.dbEnv" (dict "root" . "owner" false) | nindent 12 }}
            - {name: NETCORENOC_DB_SCHEMA, value: netcorenoc}
            - {name: NETCORENOC_LOG_JSON, value: {{ ternary "1" "" .Values.appliance.logJson | quote }}}
            - {name: HOME, value: /tmp}
          resources:
            {{- toYaml .Values.search.job.resources | nindent 12 }}
          volumeMounts:
            - {name: tmp, mountPath: /tmp}
            - {name: db-ca, mountPath: /run/netcorenoc-db, readOnly: true}
            - {name: db-password, mountPath: /run/netcorenoc-db-password, readOnly: true}
      volumes:
        - name: tmp
          emptyDir: {medium: Memory, sizeLimit: 64Mi}
        {{- include "netcorenoc.dbVolumes" (dict "root" . "owner" false) | nindent 8 }}
{{- end -}}
