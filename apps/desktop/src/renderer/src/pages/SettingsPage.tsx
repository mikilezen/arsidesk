import type {
  AppSettings,
  ProviderCatalogEntry,
  SupportedLanguage,
  ThemeMode,
} from '../types';
import { ProviderIcon } from '../components/Icons';

interface SettingsPageProps {
  settings: AppSettings;
  onUpdateSettings: (patch: Partial<AppSettings>) => void;
  providerCatalog: ProviderCatalogEntry[];
}

const LANGUAGES: SupportedLanguage[] = ['English', 'Amharic', 'Afaan Oromoo', 'Tigrinya'];

export function SettingsPage({
  settings,
  onUpdateSettings,
  providerCatalog,
}: SettingsPageProps) {
  const activeProviderEntry = providerCatalog.find(
    (p) => p.id.toLowerCase() === settings.provider.toLowerCase()
  );
  return (
    <div className="panel-body">
      <div className="panel-scroll">
        <div className="content-column">
          <h1 className="page-title">Settings</h1>
          <p className="page-subtitle">
            Configure appearance, input language, model provider, and action safeguards.
          </p>

          <h2 className="section-heading">Appearance</h2>
          <div className="settings-group">
            <div className="settings-row">
              <div>
                <div className="settings-label">Theme</div>
                <div className="settings-desc">
                  Switch between Linear-native Dark and Light surfaces.
                </div>
              </div>
              <div className="segmented-control" role="group" aria-label="Theme">
                {(['dark', 'light'] as ThemeMode[]).map((mode) => (
                  <button
                    key={mode}
                    type="button"
                    className={`segment-btn ${settings.theme === mode ? 'active' : ''}`}
                    onClick={() => onUpdateSettings({ theme: mode })}
                  >
                    {mode === 'dark' ? 'Dark' : 'Light'}
                  </button>
                ))}
              </div>
            </div>
          </div>

          <h2 className="section-heading">Language &amp; Model</h2>
          <div className="settings-group">
            <div className="settings-row">
              <div>
                <div className="settings-label">Instruction language</div>
                <div className="settings-desc">
                  Supported text and voice input language.
                </div>
              </div>
              <select
                className="select-input"
                aria-label="Instruction language"
                value={settings.language}
                onChange={(e) =>
                  onUpdateSettings({ language: e.target.value as SupportedLanguage })
                }
              >
                {LANGUAGES.map((lang) => (
                  <option key={lang} value={lang}>
                    {lang}
                  </option>
                ))}
              </select>
            </div>

            <div className="settings-row">
              <div>
                <div className="settings-label">Language model provider</div>
                <div className="settings-desc">
                  Provider used by the task planner.
                </div>
              </div>
              <div className="segmented-control" role="group" aria-label="Model provider">
                {providerCatalog.map((entry) => (
                  <button
                    key={entry.id}
                    type="button"
                    className={`segment-btn ${
                      settings.provider.toLowerCase() === entry.id.toLowerCase() ? 'active' : ''
                    }`}
                    style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}
                    onClick={() =>
                      onUpdateSettings({
                        provider: entry.id,
                        model: entry.models[0] ?? '',
                      })
                    }
                  >
                    <ProviderIcon provider={entry.id} size={13} />
                    <span>{entry.id}</span>
                  </button>
                ))}
              </div>
            </div>

            {activeProviderEntry && activeProviderEntry.models.length > 0 && (
              <div className="settings-row">
                <div>
                  <div className="settings-label">Model</div>
                  <div className="settings-desc">
                    Selected model for {activeProviderEntry.id} (used directly with no fallback).
                  </div>
                </div>
                <select
                  className="select-input"
                  aria-label="Model"
                  value={settings.model || activeProviderEntry.models[0]}
                  onChange={(e) => onUpdateSettings({ model: e.target.value })}
                >
                  {activeProviderEntry.models.map((modelId) => (
                    <option key={modelId} value={modelId}>
                      {modelId}
                    </option>
                  ))}
                </select>
              </div>
            )}
          </div>

          <h2 className="section-heading">Policy &amp; Safety</h2>
          <div className="settings-group">
            <div className="settings-row">
              <div>
                <div className="settings-label">Allow Replace / Delete actions</div>
                <div className="settings-desc">
                  Disabled by default. Even when enabled, each action requires individual approval.
                </div>
              </div>
              <button
                type="button"
                className={`btn-secondary`}
                onClick={() =>
                  onUpdateSettings({ allowReplaceDelete: !settings.allowReplaceDelete })
                }
              >
                {settings.allowReplaceDelete ? 'Enabled (Approval required)' : 'Disabled'}
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
