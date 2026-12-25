import { useCallback, useState } from 'react'
import { AppHeader } from '@/components/AppHeader'
import { ErrorState } from '@/components/ErrorState'
import { LoadingState } from '@/components/LoadingState'
import { ReadingView } from '@/features/transliteration/ReadingView'
import { UrduInput } from '@/features/transliteration/UrduInput'
import { useReadingPreferences } from '@/hooks/useReadingPreferences'
import { useTransliteration } from '@/hooks/useTransliteration'
import type { TransliterateMode } from '@/types/api'

export function App() {
  const [inputText, setInputText] = useState('')
  const [mode, setMode] = useState<TransliterateMode>('offline')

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
    error,
    activeMode,
    submit,
    cancel,
    clearResult,
  } = useTransliteration()

  const handleSubmit = useCallback(
    (textOverride?: string, modeOverride?: TransliterateMode) => {
      void submit(textOverride ?? inputText, modeOverride ?? mode)
    },
    [inputText, mode, submit],
  )

  const handleEditInput = useCallback(() => {
    clearResult()
  }, [clearResult])

  const handleStartAgain = useCallback(() => {
    setInputText('')
    clearResult()
  }, [clearResult])

  return (
    <div className="mx-auto min-h-screen w-full max-w-[780px] px-4 pt-6 pb-16 sm:px-6 sm:pt-8">
      <a href="#harf-main" className="harf-skip-link">
        Skip to content
      </a>

      <AppHeader
        resolvedTheme={resolvedTheme}
        onToggleTheme={toggleTheme}
        onResetHome={result ? handleEditInput : undefined}
      />

      <main id="harf-main">
        {!result ? (
          <>
            <UrduInput
              value={inputText}
              mode={mode}
              loading={loading}
              health={health}
              healthError={healthError}
              onChange={setInputText}
              onModeChange={setMode}
              onSubmit={handleSubmit}
              onClear={() => {
                setInputText('')
                clearResult()
              }}
            />

            {loading ? (
              <LoadingState
                modeLabel={activeMode === 'hybrid' ? 'AI Hybrid' : 'Offline'}
                onCancel={cancel}
              />
            ) : null}

            {error ? (
              <ErrorState
                message={error.message}
                canRetryOffline={error.canRetryOffline}
                onRetry={() => handleSubmit(inputText, activeMode)}
                onRetryOffline={() => {
                  setMode('offline')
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
