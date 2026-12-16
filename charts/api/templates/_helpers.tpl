{{- define "api.fullname" -}}
{{- .Release.Name | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "api.labels" -}}
app.kubernetes.io/name: {{ .Chart.Name }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end -}}

{{- define "api.ingressHost" -}}
{{- if .Values.ingress.host -}}
{{- .Values.ingress.host -}}
{{- else if .Values.preview.enabled -}}
{{- printf "pr-%v.%s" (required "preview.prNumber is required when preview.enabled is true" .Values.preview.prNumber) .Values.previewBaseDomain -}}
{{- else -}}
{{- printf "api.%s" .Values.previewBaseDomain -}}
{{- end -}}
{{- end -}}

{{- define "api.appEnv" -}}
{{- if .Values.preview.enabled -}}preview{{- else -}}local{{- end -}}
{{- end -}}
