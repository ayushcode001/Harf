import { useCallback, useState } from 'react'
import { AppHeader } from '@/components/AppHeader'
import { ErrorState } from '@/components/ErrorState'
import { LoadingState } from '@/components/LoadingState'
import { PageWorkspace } from '@/features/page/PageWorkspace'
import { ReadingView } from '@/features/transliteration/ReadingView'
import { UrduInput } from '@/features/transliteration/UrduInput'
import { useReadingPreferences } from '@/hooks/useReadingPreferences'
import { useTransliteration } from '@/hooks/useTransliteration'
import type { TransliterateMode } from '@/types/api'

export function App() {
  const [workspace, setWorkspace] = useState<'text' | 'page'>('text')
  const [pastedPage, setPastedPage] = useState<File | null>(null)
  const [inputText, setInputText] = useState('')
  const [mode, setMode] = useState<TransliterateMode>('offline')
  const [modeTouched, setModeTouched] = useState(false)

  const {
    prefs,
    resolvedTheme,
    toggleTheme,
    increaseFont,
    decreaseFont,
    resetFont,
    setScriptFilter,
    setLayout,
    toggleHighlights,
  } = useReadingPreferences()

  const {
    health,
    healthError,
    result,
    loading,
    progressMessage,
    partialUnits,
    error,
    activeMode,
    submit,
    cancel,
    clearResult,
  } = useTransliteration()

  // Default to AI Hybrid when backend reports live inference enabled (never override manual choice).
  const effectiveMode: TransliterateMode =
    !modeTouched && health?.live_inference_enabled ? 'hybrid' : mode

  const handleModeChange = useCallback((next: TransliterateMode) => {
    setModeTouched(true)
    setMode(next)
  }, [])

  const handleSubmit = useCallback(
    (textOverride?: string, modeOverride?: TransliterateMode) => {
      void submit(textOverride ?? inputText, modeOverride ?? effectiveMode)
    },
    [inputText, effectiveMode, submit],
  )

  const handleEditInput = useCallback(() => {
    clearResult()
  }, [clearResult])

  const handleStartAgain = useCallback(() => {
    setInputText('')
    clearResult()
  }, [clearResult])

  const landing = workspace === 'text' && !result

  return (
    <div
      className={`${landing ? 'folio' : ''} mx-auto min-h-screen w-full px-4 pt-6 pb-16 sm:px-6 sm:pt-8 ${
        workspace === 'page' ? 'max-w-[1080px]' : 'max-w-[780px]'
      }`}
    >
      <a href="#harf-main" className="harf-skip-link">
        Skip to content
      </a>

      <AppHeader
        resolvedTheme={resolvedTheme}
        workspace={workspace}
        onWorkspaceChange={(next) => {
          setPastedPage(null)
          setWorkspace(next)
        }}
        onToggleTheme={toggleTheme}
        onResetHome={workspace === 'text' && result ? handleEditInput : undefined}
      />

      <main id="harf-main">
        {workspace === 'page' ? (
          <PageWorkspace health={health} initialFile={pastedPage} />
        ) : !result ? (
          <>
            <UrduInput
              value={inputText}
              mode={effectiveMode}
              loading={loading}
              health={health}
              healthError={healthError}
              onChange={setInputText}
              onModeChange={handleModeChange}
              onSubmit={handleSubmit}
              onClear={() => {
                setInputText('')
                clearResult()
              }}
              onSwitchToPage={(file) => {
                setPastedPage(file ?? null)
                setWorkspace('page')
              }}
            />

            {loading ? (
              <LoadingState
                modeLabel={activeMode === 'hybrid' ? 'AI Hybrid' : 'Offline'}
                progressMessage={progressMessage}
                partialUnits={partialUnits}
                onCancel={cancel}
              />
            ) : null}

            {error ? (
              <ErrorState
                message={error.message}
                canRetryOffline={error.canRetryOffline}
                onRetry={() => handleSubmit(inputText, activeMode)}
                onRetryOffline={() => {
                  handleModeChange('offline')
                  handleSubmit(inputText, 'offline')
                }}
              />
            ) : null}
          </>
        ) : (
          <ReadingView
            result={result}
            fontScale={prefs.fontScale}
            scriptFilter={prefs.scriptFilter}
            layout={prefs.layout}
            highlightsEnabled={prefs.highlightsEnabled}
            onScriptFilterChange={setScriptFilter}
            onLayoutChange={setLayout}
            onToggleHighlights={toggleHighlights}
            onIncreaseFont={increaseFont}
            onDecreaseFont={decreaseFont}
            onResetFont={resetFont}
            onEditInput={handleEditInput}
            onStartAgain={handleStartAgain}
          />
        )}
      </main>
    </div>
  )
}

export default App
