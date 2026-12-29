import { Check, Copy, Download, FileCode2 } from 'lucide-react'
import { useState } from 'react'
import type { PageTransliterateResponse } from '@/types/api'

interface PageExportProps {
  result: PageTransliterateResponse
  sourceFilename?: string
}

function escapeHtml(text: string): string {
  return text
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;')
}

function buildPlainTextEdition(result: PageTransliterateResponse, filename?: string): string {
  const header = [
    'Harf — حرف (One language. Three scripts.)',
    filename ? `Source page: ${filename}` : null,
    `Mode: ${result.mode_requested} | Status: ${result.overall_status}`,
    '',
    '— URDU —',
    result.original,
    '',
    '— DEVANAGARI —',
    result.devanagari,
    '',
    '— ROMAN URDU —',
    result.roman,
    '',
  ].filter((line): line is string => line !== null)
  return header.join('\n')
}

function buildPrintableHtml(result: PageTransliterateResponse, filename?: string): string {
  const origParagraphs = result.original
    .split(/\n{2,}/)
    .map((block) => `<p class="ur" dir="rtl" lang="ur">${escapeHtml(block).replaceAll('\n', '<br>')}</p>`)
    .join('\n')
  const devaParagraphs = result.devanagari
    .split(/\n{2,}/)
    .map((block) => `<p class="deva" dir="ltr" lang="hi">${escapeHtml(block).replaceAll('\n', '<br>')}</p>`)
    .join('\n')
  const romParagraphs = result.roman
    .split(/\n{2,}/)
    .map((block) => `<p class="roman" dir="ltr" lang="ur-Latn">${escapeHtml(block).replaceAll('\n', '<br>')}</p>`)
    .join('\n')

  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Harf Edition${filename ? ` — ${escapeHtml(filename)}` : ''}</title>
  <style>
    body { font-family: Georgia, serif; background: #f7f3ec; color: #1e1b18; max-width: 820px; margin: 2rem auto; padding: 0 1.5rem; }
    header { border-bottom: 1px solid #dad0c1; padding-bottom: 0.75rem; margin-bottom: 1.5rem; }
    h1 { margin: 0; font-size: 1.5rem; color: #6b2434; }
    .meta { margin: 0.35rem 0 0; font-size: 0.85rem; color: #5c534b; }
    section { margin-bottom: 1.75rem; page-break-inside: avoid; }
    h2 { font-size: 0.78rem; letter-spacing: 0.08em; text-transform: uppercase; color: #5c534b; border-bottom: 1px solid #e7dfd2; padding-bottom: 0.25rem; }
    .ur { font-family: 'Noto Nastaliq Urdu', serif; font-size: 1.45rem; line-height: 2.35; text-align: right; }
    .deva { font-family: 'Noto Serif Devanagari', serif; font-size: 1.18rem; line-height: 1.9; }
    .roman { font-family: 'EB Garamond', Georgia, serif; font-size: 1.22rem; line-height: 1.65; }
    @media print { body { background: #ffffff; margin: 0.75in auto; } }
  </style>
</head>
<body>
  <header>
    <h1>Harf — حرف</h1>
    <p class="meta">One language. Three scripts.${filename ? ` · ${escapeHtml(filename)}` : ''} · ${escapeHtml(result.mode_requested)}</p>
  </header>
  <section><h2>Urdu</h2>${origParagraphs}</section>
  <section><h2>Devanagari</h2>${devaParagraphs}</section>
  <section><h2>Roman Urdu</h2>${romParagraphs}</section>
</body>
</html>`
}

function triggerDownload(content: string, filename: string, mimeType: string): void {
  const blob = new Blob([content], { type: mimeType })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}

export function PageExport({ result, sourceFilename }: PageExportProps) {
  const [copied, setCopied] = useState(false)
  const baseName = (sourceFilename ?? 'harf-page').replace(/\.[^.]+$/, '') || 'harf-page'

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(buildPlainTextEdition(result, sourceFilename))
      setCopied(true)
      setTimeout(() => setCopied(false), 1800)
    } catch {
      setCopied(false)
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-2">
      <button
        type="button"
        onClick={() => void handleCopy()}
        className="harf-btn harf-interactive inline-flex items-center gap-1.5 rounded border border-[var(--harf-rule)] bg-transparent px-3 py-1.5 text-[0.8125rem] text-[var(--harf-ink)] hover:border-[var(--harf-ink-secondary)] cursor-pointer"
      >
        {copied ? <Check className="h-3.5 w-3.5" aria-hidden="true" /> : <Copy className="h-3.5 w-3.5" aria-hidden="true" />}
        <span>{copied ? 'Copied 3-script edition' : 'Copy all'}</span>
      </button>
      <span role="status" aria-live="polite" className="sr-only">
        {copied ? 'Copied three-script edition to clipboard' : ''}
      </span>

      <button
        type="button"
        onClick={() =>
          triggerDownload(
            buildPlainTextEdition(result, sourceFilename),
            `${baseName}.harf.txt`,
            'text/plain;charset=utf-8',
          )
        }
        className="harf-btn harf-interactive inline-flex items-center gap-1.5 rounded border border-[var(--harf-rule)] bg-transparent px-3 py-1.5 text-[0.8125rem] text-[var(--harf-ink)] hover:border-[var(--harf-ink-secondary)] cursor-pointer"
      >
        <Download className="h-3.5 w-3.5" aria-hidden="true" />
        <span>Download .txt</span>
      </button>

      <button
        type="button"
        onClick={() =>
          triggerDownload(
            buildPrintableHtml(result, sourceFilename),
            `${baseName}.harf.html`,
            'text/html;charset=utf-8',
          )
        }
        className="harf-btn harf-interactive inline-flex items-center gap-1.5 rounded border border-[var(--harf-rule)] bg-transparent px-3 py-1.5 text-[0.8125rem] text-[var(--harf-ink)] hover:border-[var(--harf-ink-secondary)] cursor-pointer"
      >
        <FileCode2 className="h-3.5 w-3.5" aria-hidden="true" />
        <span>Printable HTML</span>
      </button>
    </div>
  )
}
