"use client";

/**
 * LLM settings — bring your own model provider.
 *
 * A user saves a provider preset (or a custom OpenAI-compatible endpoint), a
 * base URL, a model id and their own API key; one saved configuration is the
 * default every AI feature uses for that user. With nothing saved, the
 * deployment's environment provider is used, exactly as before.
 *
 * The security shape of this page is deliberate: the API key field is a
 * write-only password input. It is sent once, on save or test, and the page
 * never receives it back — saved configurations show only that a key is
 * stored. Leaving the field blank while editing keeps the stored key.
 */
import * as React from "react";
import {
  Bot,
  CheckCircle2,
  Eye,
  EyeOff,
  KeyRound,
  Loader2,
  Pencil,
  RefreshCw,
  Save,
  Star,
  Trash2,
  TriangleAlert,
  X,
} from "lucide-react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ConfirmDialog } from "@/components/shared/ConfirmDialog";
import { ErrorState } from "@/components/shared/ErrorState";
import { LoadingPage } from "@/components/shared/Loading";
import { PageHeader } from "@/components/shared/PageHeader";
import { AiToolsNav } from "@/features/ai/AiToolsNav";
import { ApiError } from "@/lib/api/config";
import { errorMessage } from "@/lib/api/client";
import type { LlmProviderConfig, LlmProviderTestResult } from "@/lib/api/types";
import {
  useAiStatus,
  useCreateLlmProvider,
  useDeleteLlmProvider,
  useDiscoverLlmModels,
  useLlmProviderPresets,
  useLlmProviders,
  useSetDefaultLlmProvider,
  useTestLlmDraft,
  useTestLlmProvider,
  useUpdateLlmProvider,
} from "@/lib/hooks/use-ai";

interface FormState {
  provider_key: string;
  label: string;
  base_url: string;
  model: string;
  api_key: string;
  is_default: boolean;
}

const FALLBACK_FORM: FormState = {
  provider_key: "groq",
  label: "",
  base_url: "https://api.groq.com/openai/v1",
  model: "openai/gpt-oss-120b",
  api_key: "",
  is_default: true,
};

export default function LlmSettingsPage() {
  const statusQuery = useAiStatus();
  const providersQuery = useLlmProviders();
  const presetsQuery = useLlmProviderPresets();
  const createProvider = useCreateLlmProvider();
  const updateProvider = useUpdateLlmProvider();
  const deleteProvider = useDeleteLlmProvider();
  const setDefault = useSetDefaultLlmProvider();
  const testSaved = useTestLlmProvider();
  const testDraft = useTestLlmDraft();
  const discoverModels = useDiscoverLlmModels();

  const [form, setForm] = React.useState<FormState>(FALLBACK_FORM);
  const [editingId, setEditingId] = React.useState<number | null>(null);
  const [fieldErrors, setFieldErrors] = React.useState<Record<string, string>>({});
  const [submitError, setSubmitError] = React.useState<string | null>(null);
  const [savedNotice, setSavedNotice] = React.useState<string | null>(null);
  const [testResult, setTestResult] = React.useState<LlmProviderTestResult | null>(null);
  const [showKey, setShowKey] = React.useState(false);
  const [discovered, setDiscovered] = React.useState<string[]>([]);
  const [discoverMessage, setDiscoverMessage] = React.useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = React.useState<LlmProviderConfig | null>(null);
  const formRef = React.useRef<HTMLDivElement>(null);

  // The add form starts as "use as default" only when nothing is saved yet,
  // so adding a second provider does not silently steal the default (the
  // server forces it for a first provider either way).
  const didInitDefault = React.useRef(false);
  React.useEffect(() => {
    if (!providersQuery.data || didInitDefault.current) return;
    didInitDefault.current = true;
    setForm((previous) =>
      editingId == null
        ? { ...previous, is_default: providersQuery.data.length === 0 }
        : previous,
    );
  }, [providersQuery.data, editingId]);

  const presets = presetsQuery.data ?? [];
  const selectedPreset = presets.find((preset) => preset.key === form.provider_key);
  const providers = providersQuery.data ?? [];
  const defaultConfig = providers.find((config) => config.is_default);
  const isMutating = createProvider.isPending || updateProvider.isPending;
  const isTesting = testSaved.isPending || testDraft.isPending;

  function update<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((previous) => ({ ...previous, [key]: value }));
    setSavedNotice(null);
  }

  function changeProvider(providerKey: string) {
    const preset = presets.find((item) => item.key === providerKey);
    setForm((previous) => ({
      ...previous,
      provider_key: providerKey,
      base_url: preset?.base_url ?? previous.base_url,
      model: preset?.default_model ?? previous.model,
    }));
    setDiscovered([]);
    setDiscoverMessage(null);
  }

  function resetForm() {
    const groq = presets.find((preset) => preset.key === "groq");
    setForm({
      provider_key: groq?.key ?? FALLBACK_FORM.provider_key,
      label: "",
      base_url: groq?.base_url ?? FALLBACK_FORM.base_url,
      model: groq?.default_model ?? FALLBACK_FORM.model,
      api_key: "",
      is_default: providers.length === 0,
    });
    setEditingId(null);
    setFieldErrors({});
    setSubmitError(null);
    setShowKey(false);
    setDiscovered([]);
    setDiscoverMessage(null);
  }

  function startEdit(config: LlmProviderConfig) {
    setEditingId(config.id);
    setForm({
      provider_key: config.provider_key,
      label: config.label,
      base_url: config.base_url,
      model: config.model,
      api_key: "",
      is_default: config.is_default,
    });
    setFieldErrors({});
    setSubmitError(null);
    setSavedNotice(null);
    setTestResult(null);
    setDiscovered([]);
    setDiscoverMessage(null);
    formRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function applyError(error: unknown, fallback: string) {
    if (error instanceof ApiError && error.isValidation) {
      setFieldErrors(error.fieldErrors);
      setSubmitError(null);
    } else {
      setSubmitError(errorMessage(error, fallback));
      setFieldErrors({});
    }
  }

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFieldErrors({});
    setSubmitError(null);
    setSavedNotice(null);
    setTestResult(null);

    if (!form.model.trim()) {
      setFieldErrors({ model: "Enter the model id to use." });
      return;
    }
    if (selectedPreset?.requires_api_key && editingId == null && !form.api_key.trim()) {
      setFieldErrors({ api_key: `An API key is required for ${selectedPreset.label}.` });
      return;
    }

    try {
      if (editingId != null) {
        await updateProvider.mutateAsync({
          id: editingId,
          body: {
            provider_key: form.provider_key,
            label: form.label.trim() || undefined,
            base_url: form.base_url.trim() || undefined,
            model: form.model.trim(),
            is_default: form.is_default,
            ...(form.api_key.trim() ? { api_key: form.api_key } : {}),
          },
        });
        setSavedNotice("Provider updated. The new settings apply to AI features right away.");
      } else {
        await createProvider.mutateAsync({
          provider_key: form.provider_key,
          label: form.label.trim() || undefined,
          base_url: form.base_url.trim() || null,
          model: form.model.trim(),
          api_key: form.api_key,
          is_default: form.is_default,
        });
        setSavedNotice("Provider saved. It is ready to use — test the connection to confirm it answers.");
      }
      setEditingId(null);
      setForm((previous) => ({ ...previous, api_key: "" }));
    } catch (caught) {
      applyError(caught, "We could not save this provider.");
    }
  }

  async function handleTestDraft() {
    setTestResult(null);
    setSubmitError(null);
    setFieldErrors({});
    if (!form.model.trim()) {
      setFieldErrors({ model: "Enter the model id to test." });
      return;
    }
    try {
      const result =
        editingId != null && !form.api_key.trim()
          ? await testSaved.mutateAsync(editingId)
          : await testDraft.mutateAsync({
              provider_key: form.provider_key,
              base_url: form.base_url.trim() || null,
              model: form.model.trim(),
              api_key: form.api_key,
            });
      setTestResult(
        editingId != null && !form.api_key.trim()
          ? {
              ...result,
              message: `${result.message} Tested the saved version — save your edits first to test changed fields.`,
            }
          : result,
      );
    } catch (caught) {
      applyError(caught, "The connection test could not run.");
    }
  }

  async function handleTestSaved(id: number) {
    setTestResult(null);
    setSubmitError(null);
    try {
      setTestResult(await testSaved.mutateAsync(id));
    } catch (caught) {
      applyError(caught, "The connection test could not run.");
    }
  }

  async function handleFetchModels() {
    setDiscoverMessage(null);
    setSubmitError(null);
    try {
      const result =
        editingId != null && !form.api_key.trim()
          ? await discoverModels.mutateAsync({ savedId: editingId })
          : await discoverModels.mutateAsync({
              provider_key: form.provider_key,
              base_url: form.base_url.trim() || null,
              api_key: form.api_key,
            });
      setDiscoverMessage(result.message);
      setDiscovered(result.ok ? result.models : []);
    } catch (caught) {
      applyError(caught, "The model list could not be fetched.");
    }
  }

  async function handleSetDefault(id: number) {
    setSubmitError(null);
    try {
      const config = await setDefault.mutateAsync(id);
      setSavedNotice(`${config.label} is now the default provider for AI features.`);
    } catch (caught) {
      applyError(caught, "The default provider could not be changed.");
    }
  }

  if (providersQuery.isPending || presetsQuery.isPending) {
    return <LoadingPage label="Loading LLM settings" />;
  }
  if (providersQuery.isError) {
    return (
      <div className="space-y-4">
        <PageHeader title="LLM settings" />
        <ErrorState error={providersQuery.error} onRetry={() => void providersQuery.refetch()} />
      </div>
    );
  }
  if (presetsQuery.isError) {
    return (
      <div className="space-y-4">
        <PageHeader title="LLM settings" />
        <ErrorState error={presetsQuery.error} onRetry={() => void presetsQuery.refetch()} />
      </div>
    );
  }

  const status = statusQuery.data;
  const currentProviderText = !status?.enabled
    ? "No provider is configured yet, so the AI assistant, roadmaps, job analysis, CV advice and mock interviews are unavailable. Everything else in CareerLens works without one."
    : status.source === "user"
      ? `AI features are using ${defaultConfig?.label ?? status.provider_key} — ${status.model} (your saved default).`
      : `AI features are using the deployment's provider — ${status.model} (environment settings). Save your own below to override it for your account.`;

  return (
    <div className="space-y-6">
      <PageHeader
        title="LLM settings"
        description="Connect your own model provider and choose which model powers the AI assistant, roadmaps, job analysis, CV advice and mock interviews for your account."
      />
      <AiToolsNav />

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Bot className="h-5 w-5 text-primary" aria-hidden="true" />
            Currently in use
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          <p className="text-sm">{currentProviderText}</p>
          <p className="text-xs text-muted-foreground">
            Your API key is encrypted before it is stored and is never shown again — not
            here, not in logs, and not in any API response. It is used only to call the
            provider you configured, for your requests.
          </p>
        </CardContent>
      </Card>

      {savedNotice ? (
        <Alert>
          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
          <AlertDescription role="status">{savedNotice}</AlertDescription>
        </Alert>
      ) : null}
      {submitError ? (
        <Alert variant="destructive">
          <TriangleAlert className="h-4 w-4" aria-hidden="true" />
          <AlertDescription role="alert">{submitError}</AlertDescription>
        </Alert>
      ) : null}
      {testResult ? (
        <Alert variant={testResult.ok ? undefined : "destructive"}>
          {testResult.ok ? (
            <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
          ) : (
            <TriangleAlert className="h-4 w-4" aria-hidden="true" />
          )}
          <AlertDescription role="status">
            {testResult.message}
            {testResult.latency_ms != null ? ` (${testResult.latency_ms} ms)` : ""}
            {testResult.models_available != null
              ? ` ${testResult.models_available} model(s) advertised.`
              : ""}
          </AlertDescription>
        </Alert>
      ) : null}

      <section aria-labelledby="saved-providers-heading" className="space-y-3">
        <h2 id="saved-providers-heading" className="text-lg font-semibold">
          Your providers
        </h2>
        {providers.length === 0 ? (
          <Card className="border-dashed">
            <CardContent className="py-8 text-center">
              <Bot className="mx-auto h-8 w-8 text-muted-foreground" aria-hidden="true" />
              <p className="mt-3 font-medium">No provider saved yet</p>
              <p className="mx-auto mt-1 max-w-md text-sm text-muted-foreground">
                Add a provider below — for example a Groq, OpenAI or OpenRouter key, or a
                local Ollama server — then test the connection before saving.
              </p>
            </CardContent>
          </Card>
        ) : (
          <ul className="space-y-3">
            {providers.map((config) => {
              const preset = presets.find((item) => item.key === config.provider_key);
              return (
                <li key={config.id}>
                  <Card>
                    <CardContent className="space-y-3 p-4">
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div className="min-w-0 space-y-1">
                          <p className="flex flex-wrap items-center gap-2 font-medium">
                            {config.label}
                            {config.is_default ? (
                              <span className="rounded-full bg-primary/10 px-2 py-0.5 text-xs font-medium text-primary">
                                Default
                              </span>
                            ) : null}
                          </p>
                          <p className="text-sm text-muted-foreground">
                            {preset?.label ?? config.provider_key} ·{" "}
                            <span className="font-mono text-xs">{config.model}</span>
                          </p>
                          <p className="break-all font-mono text-xs text-muted-foreground">
                            {config.base_url}
                          </p>
                          <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
                            <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
                            {config.has_api_key
                              ? "API key saved (encrypted)"
                              : "No API key — local endpoint"}
                          </p>
                          {config.last_test_status ? (
                            <p
                              className={
                                config.last_test_status === "ok"
                                  ? "text-xs text-emerald-700 dark:text-emerald-400"
                                  : "text-xs text-destructive"
                              }
                            >
                              Last test: {config.last_test_status === "ok" ? "passed" : "failed"}
                              {config.last_test_message ? ` — ${config.last_test_message}` : ""}
                            </p>
                          ) : null}
                        </div>
                        <div className="flex flex-wrap gap-2">
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={testSaved.isPending}
                            onClick={() => void handleTestSaved(config.id)}
                          >
                            {testSaved.isPending ? (
                              <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" />
                            ) : (
                              <CheckCircle2 className="mr-2 h-4 w-4" aria-hidden="true" />
                            )}
                            Test
                          </Button>
                          {!config.is_default ? (
                            <Button
                              size="sm"
                              variant="outline"
                              disabled={setDefault.isPending}
                              onClick={() => void handleSetDefault(config.id)}
                            >
                              <Star className="mr-2 h-4 w-4" aria-hidden="true" />
                              Set default
                            </Button>
                          ) : null}
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => startEdit(config)}
                          >
                            <Pencil className="mr-2 h-4 w-4" aria-hidden="true" />
                            Edit
                          </Button>
                          <Button
                            size="sm"
                            variant="destructive"
                            onClick={() => setDeleteTarget(config)}
                          >
                            <Trash2 className="mr-2 h-4 w-4" aria-hidden="true" />
                            Delete
                          </Button>
                        </div>
                      </div>
                    </CardContent>
                  </Card>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      <div ref={formRef} className="scroll-mt-24">
        <Card>
          <CardHeader>
            <CardTitle>{editingId != null ? "Edit provider" : "Add a provider"}</CardTitle>
            <CardDescription>
              {editingId != null
                ? "Leave the API key field blank to keep the saved key. Changing the provider resets the base URL and model unless you set new ones."
                : "Test the connection first if you like — nothing is saved until you press Save provider."}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit} noValidate className="space-y-5">
              <div className="grid gap-4 md:grid-cols-2">
                <div className="space-y-2">
                  <Label htmlFor="provider_key">Provider</Label>
                  <select
                    id="provider_key"
                    value={form.provider_key}
                    onChange={(event) => changeProvider(event.target.value)}
                    className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                    aria-invalid={Boolean(fieldErrors.provider_key)}
                  >
                    {presets.map((preset) => (
                      <option key={preset.key} value={preset.key}>
                        {preset.label}
                      </option>
                    ))}
                  </select>
                  {fieldErrors.provider_key ? (
                    <p className="text-sm text-destructive">{fieldErrors.provider_key}</p>
                  ) : null}
                </div>

                <div className="space-y-2">
                  <Label htmlFor="label">Name (optional)</Label>
                  <Input
                    id="label"
                    maxLength={120}
                    value={form.label}
                    onChange={(event) => update("label", event.target.value)}
                    placeholder={selectedPreset?.label ?? "My provider"}
                    aria-invalid={Boolean(fieldErrors.label)}
                  />
                  {fieldErrors.label ? (
                    <p className="text-sm text-destructive">{fieldErrors.label}</p>
                  ) : null}
                </div>
              </div>

              <div className="space-y-2">
                <Label htmlFor="base_url">Base URL</Label>
                <Input
                  id="base_url"
                  maxLength={500}
                  value={form.base_url}
                  onChange={(event) => update("base_url", event.target.value)}
                  placeholder="https://api.groq.com/openai/v1"
                  className="font-mono text-sm"
                  aria-describedby="base-url-hint"
                  aria-invalid={Boolean(fieldErrors.base_url)}
                />
                <p id="base-url-hint" className="text-xs text-muted-foreground">
                  The provider&apos;s OpenAI-compatible endpoint. HTTPS is required, except
                  for a local model server such as Ollama on{" "}
                  <span className="font-mono">http://localhost:11434/v1</span>.
                </p>
                {fieldErrors.base_url ? (
                  <p className="text-sm text-destructive">{fieldErrors.base_url}</p>
                ) : null}
              </div>

              <div className="space-y-2">
                <div className="flex flex-wrap items-end gap-3">
                  <div className="min-w-64 flex-1 space-y-2">
                    <Label htmlFor="model">Model</Label>
                    <Input
                      id="model"
                      maxLength={200}
                      value={form.model}
                      onChange={(event) => update("model", event.target.value)}
                      placeholder={selectedPreset?.default_model ?? "model-id"}
                      className="font-mono text-sm"
                      list="model-suggestions"
                      aria-describedby="model-hint"
                      aria-invalid={Boolean(fieldErrors.model)}
                    />
                    <datalist id="model-suggestions">
                      {(selectedPreset?.suggested_models ?? []).map((model) => (
                        <option key={model} value={model} />
                      ))}
                      {discovered.map((model) => (
                        <option key={model} value={model} />
                      ))}
                    </datalist>
                  </div>
                  <Button
                    type="button"
                    variant="outline"
                    disabled={discoverModels.isPending}
                    onClick={() => void handleFetchModels()}
                  >
                    {discoverModels.isPending ? (
                      <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" />
                    ) : (
                      <RefreshCw className="mr-2 h-4 w-4" aria-hidden="true" />
                    )}
                    Fetch models
                  </Button>
                </div>
                <p id="model-hint" className="text-xs text-muted-foreground">
                  Pick a suggested model, fetch the provider&apos;s list, or type any model
                  id the endpoint offers.
                </p>
                {discoverMessage ? (
                  <p className="text-sm text-muted-foreground" role="status">
                    {discoverMessage}
                  </p>
                ) : null}
                {discovered.length > 0 ? (
                  <div className="space-y-2">
                    <Label htmlFor="discovered_model">Models this endpoint offers</Label>
                    <select
                      id="discovered_model"
                      value={discovered.includes(form.model) ? form.model : ""}
                      onChange={(event) => update("model", event.target.value)}
                      className="h-10 w-full rounded-md border border-input bg-background px-3 font-mono text-sm"
                    >
                      <option value="">Choose a model…</option>
                      {discovered.map((model) => (
                        <option key={model} value={model}>
                          {model}
                        </option>
                      ))}
                    </select>
                  </div>
                ) : null}
                {fieldErrors.model ? (
                  <p className="text-sm text-destructive">{fieldErrors.model}</p>
                ) : null}
              </div>

              <div className="space-y-2">
                <Label htmlFor="api_key">API key</Label>
                <div className="flex gap-2">
                  <Input
                    id="api_key"
                    type={showKey ? "text" : "password"}
                    autoComplete="off"
                    autoCorrect="off"
                    spellCheck={false}
                    value={form.api_key}
                    onChange={(event) => update("api_key", event.target.value)}
                    placeholder={
                      editingId != null
                        ? "Leave blank to keep the saved key"
                        : selectedPreset?.requires_api_key
                          ? "Paste your provider API key"
                          : "No key needed for this provider (optional)"
                    }
                    className="font-mono text-sm"
                    aria-describedby="api-key-hint"
                    aria-invalid={Boolean(fieldErrors.api_key)}
                  />
                  <Button
                    type="button"
                    variant="outline"
                    size="icon"
                    onClick={() => setShowKey((shown) => !shown)}
                    aria-label={showKey ? "Hide API key" : "Show API key"}
                    aria-pressed={showKey}
                  >
                    {showKey ? (
                      <EyeOff className="h-4 w-4" aria-hidden="true" />
                    ) : (
                      <Eye className="h-4 w-4" aria-hidden="true" />
                    )}
                  </Button>
                </div>
                <p id="api-key-hint" className="text-xs text-muted-foreground">
                  {editingId != null
                    ? "Stored keys are never shown. Enter a new key only to replace the saved one."
                    : "Encrypted before it is stored, and only ever sent to the provider above."}
                </p>
                {fieldErrors.api_key ? (
                  <p className="text-sm text-destructive">{fieldErrors.api_key}</p>
                ) : null}
              </div>

              <div className="flex items-center gap-2">
                <Checkbox
                  id="is_default"
                  checked={form.is_default}
                  onCheckedChange={(checked) => update("is_default", checked === true)}
                />
                <Label htmlFor="is_default" className="font-normal">
                  Use as my default provider
                </Label>
              </div>

              <div className="flex flex-wrap items-center gap-3">
                <Button type="submit" disabled={isMutating}>
                  {isMutating ? (
                    <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" />
                  ) : (
                    <Save className="mr-2 h-4 w-4" aria-hidden="true" />
                  )}
                  {isMutating
                    ? "Saving…"
                    : editingId != null
                      ? "Save changes"
                      : "Save provider"}
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  disabled={isTesting}
                  onClick={() => void handleTestDraft()}
                >
                  {isTesting ? (
                    <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" />
                  ) : (
                    <CheckCircle2 className="mr-2 h-4 w-4" aria-hidden="true" />
                  )}
                  Test connection
                </Button>
                {editingId != null ? (
                  <Button type="button" variant="ghost" onClick={resetForm}>
                    <X className="mr-2 h-4 w-4" aria-hidden="true" />
                    Cancel edit
                  </Button>
                ) : null}
              </div>
            </form>
          </CardContent>
        </Card>
      </div>

      <ConfirmDialog
        open={deleteTarget != null}
        onOpenChange={(open) => {
          if (!open) setDeleteTarget(null);
        }}
        title="Delete this provider?"
        isPending={deleteProvider.isPending}
        description={
          <>
            <p>
              This removes <span className="font-medium text-foreground">{deleteTarget?.label}</span>{" "}
              ({deleteTarget?.model}) and its stored API key.
            </p>
            {deleteTarget?.is_default ? (
              <p className="font-medium text-foreground">
                It is your default provider. Another saved provider will become the default;
                if none remains, AI features fall back to this deployment&apos;s settings.
              </p>
            ) : (
              <p>Your default provider is unaffected.</p>
            )}
          </>
        }
        onConfirm={async () => {
          if (!deleteTarget) return;
          try {
            await deleteProvider.mutateAsync(deleteTarget.id);
            if (editingId === deleteTarget.id) resetForm();
            setSavedNotice(`Deleted ${deleteTarget.label}.`);
            setDeleteTarget(null);
          } catch (caught) {
            setDeleteTarget(null);
            applyError(caught, "This provider could not be deleted.");
          }
        }}
      />
    </div>
  );
}
