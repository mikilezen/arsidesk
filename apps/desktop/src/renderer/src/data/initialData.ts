import type { ExamplePrompt, HistoryItem, TraceItem } from '../types';

export const EXAMPLE_PROMPTS: ExamplePrompt[] = [
  {
    id: 'ex-1',
    title: 'Create a 10-slide deck in PowerPoint',
    description: 'Open PowerPoint and generate a 10-slide presentation with a title slide, key sections, and summary.',
    prompt: 'Open PowerPoint and generate a 10-slide presentation with a clear outline, structured slides, and summary.',
    app: 'PowerPoint',
  },
  {
    id: 'ex-2',
    title: 'Draft a formatted report in Word',
    description: 'Open Microsoft Word, structure headings and sections, and format a clean document.',
    prompt: 'Open Microsoft Word and draft a formatted report with headings, bullet points, and a summary table.',
    app: 'Word',
  },
  {
    id: 'ex-3',
    title: 'Calculate totals in Excel',
    description: 'Open Excel, organize rows and columns, compute category totals, and highlight key values.',
    prompt: 'Open Excel, compute category totals with formulas, and highlight key variances.',
    app: 'Excel',
  },
];

export const INITIAL_HISTORY: HistoryItem[] = [
  {
    id: 'hist-1',
    summary: 'Prepared Q4 summary report and saved to Documents',
    tool: 'Word',
    status: 'completed',
    timestamp: '~1hr ago',
    outputPath: 'Documents\\Reports\\Q4_Summary.docx',
  },
  {
    id: 'hist-2',
    summary: 'Updated budget_2026.xlsx formulas and summary sheet',
    tool: 'Excel',
    status: 'pending',
    timestamp: '~3hr ago',
    outputPath: 'Documents\\Finance\\budget_2026.xlsx',
  },
  {
    id: 'hist-3',
    summary: 'Replace archived presentation deck in shared folder',
    tool: 'PowerPoint',
    status: 'failed',
    timestamp: 'Yesterday',
  },
];

export const INITIAL_TRACES: TraceItem[] = [
  {
    id: 'trace-1',
    title: 'Q4 Summary Document Generation',
    subtitle: 'Microsoft Word · 4 verified steps',
    app: 'Word',
    status: 'completed',
    verified: true,
    steps: [
      {
        time: '18:30',
        title: 'Read authorized folder scope (Documents\\Q4)',
        toolCall: 'files.list_dir',
        app: 'Files',
      },
      {
        time: '18:31',
        title: 'Launch Microsoft Word and create blank document',
        toolCall: 'uia.open_app',
        app: 'Word',
      },
      {
        time: '18:32',
        title: 'Insert structured headings and summary table',
        toolCall: 'word.insert_sections',
        app: 'Word',
      },
      {
        time: '18:33',
        title: 'Verify saved file on disk (Q4_Summary.docx)',
        toolCall: 'verify.check_file',
        app: 'Word',
      },
    ],
  },
  {
    id: 'trace-2',
    title: 'Monthly Budget Rollup',
    subtitle: 'Microsoft Excel · 3 verified steps',
    app: 'Excel',
    status: 'completed',
    verified: true,
    steps: [
      {
        time: '14:10',
        title: 'Open budget_2026.xlsx in Microsoft Excel',
        toolCall: 'excel.open_workbook',
        app: 'Excel',
      },
      {
        time: '14:11',
        title: 'Apply SUM formulas to Expenses column',
        toolCall: 'excel.write_formula',
        app: 'Excel',
      },
      {
        time: '14:12',
        title: 'Verify recalculated totals and save workbook',
        toolCall: 'verify.check_cells',
        app: 'Excel',
      },
    ],
  },
  {
    id: 'trace-3',
    title: 'Archive Deck Replacement (Blocked)',
    subtitle: 'Microsoft PowerPoint · Stopped by policy',
    app: 'PowerPoint',
    status: 'failed',
    verified: false,
    steps: [
      {
        time: '11:05',
        title: 'Propose replacing existing deck in Shared\\Decks',
        toolCall: 'policy.check_replace',
        app: 'PowerPoint',
      },
      {
        time: '11:05',
        title: 'Denied: Replace/Delete is disabled by default',
        toolCall: 'policy.deny',
        app: 'PowerPoint',
      },
    ],
  },
];
