import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Activity,
  ArrowDownToLine,
  ArrowUpRight,
  BellRing,
  CheckCircle2,
  Clock3,
  FileText,
  Gauge,
  LayoutDashboard,
  ListChecks,
  LoaderCircle,
  Plus,
  RefreshCw,
  TriangleAlert,
  Users,
  X,
  Zap,
} from 'lucide-react'
import {
  BrowserRouter,
  NavLink,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from 'react-router-dom'
import {
  getEmployeeUpdates,
  getLatestDigest,
  getWorkflowHistory,
  getWorkflowLogs,
  healthCheck,
  previewNotification,
  runWorkflow,
  submitEmployeeUpdate,
  updateNotificationApproval,
} from './api'

const navigation = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/updates', label: 'Employee Updates', icon: Users },
  { to: '/digest', label: 'Daily Digest', icon: FileText },
  { to: '/history', label: 'Execution History', icon: Clock3 },
  { to: '/logs', label: 'Error Logs', icon: TriangleAlert },
]

const pageDetails = {
  '/': ['Overview', 'Daily standup overview'],
  '/updates': ['Team input', 'Employee updates'],
  '/digest': ['Automation', 'Daily digest'],
  '/history': ['Audit trail', 'Execution history'],
  '/logs': ['Operations', 'Error logs'],
}

export default function App() {
  return (
    <BrowserRouter>
      <ApplicationShell />
    </BrowserRouter>
  )
}

function ApplicationShell() {
  const location = useLocation()
  const [apiOnline, setApiOnline] = useState(null)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const details = pageDetails[location.pathname] ?? pageDetails['/']

  useEffect(() => {
    let active = true
    const checkApi = async () => {
      try {
        await healthCheck()
        if (active) setApiOnline(true)
      } catch {
        if (active) setApiOnline(false)
      }
    }

    checkApi()
    const intervalId = window.setInterval(checkApi, 30000)
    return () => {
      active = false
      window.clearInterval(intervalId)
    }
  }, [])

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col bg-[#10233f] text-white lg:flex">
        <Brand />
        <nav className="mt-9 flex-1 space-y-1 px-3" aria-label="Main navigation">
          {navigation.map((item) => (
            <NavigationItem key={item.to} item={item} />
          ))}
        </nav>
      </aside>

      <div className="min-h-screen lg:pl-64">
        <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/95 backdrop-blur">
          <div className="flex h-[74px] items-center justify-between px-4 sm:px-7">
            <div className="flex items-center gap-3">
              <button
                type="button"
                className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 lg:hidden"
                aria-label="Toggle navigation"
                aria-expanded={mobileMenuOpen}
                onClick={() => setMobileMenuOpen((open) => !open)}
              >
                <ListChecks size={20} />
              </button>
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-teal-700">
                  {details[0]}
                </p>
                <h1 className="mt-0.5 text-lg font-bold tracking-tight text-[#10233f] sm:text-xl">
                  {details[1]}
                </h1>
              </div>
            </div>
            <div className="flex items-center gap-2 rounded-full bg-slate-50 px-3 py-2 text-xs font-medium text-slate-600">
              <span
                className={`h-2 w-2 rounded-full ${
                  apiOnline === null
                    ? 'bg-amber-400'
                    : apiOnline
                      ? 'bg-emerald-500'
                      : 'bg-rose-500'
                }`}
              />
              <span className="hidden sm:inline">
                {apiOnline === null
                  ? 'Connecting'
                  : apiOnline
                    ? 'API connected'
                    : 'API unavailable'}
              </span>
            </div>
          </div>
          {mobileMenuOpen && (
            <nav
              className="grid grid-cols-2 gap-1 border-t border-slate-100 p-3 sm:grid-cols-3 lg:hidden"
              aria-label="Mobile navigation"
            >
              {navigation.map((item) => (
                <NavigationItem
                  key={item.to}
                  item={item}
                  onNavigate={() => setMobileMenuOpen(false)}
                  mobile
                />
              ))}
            </nav>
          )}
        </header>

        <main className="mx-auto max-w-[1500px] p-4 sm:p-7 xl:p-9">
          <Routes>
            <Route path="/" element={<DashboardPage />} />
            <Route path="/updates" element={<EmployeeUpdatesPage />} />
            <Route path="/digest" element={<DailyDigestPage />} />
            <Route path="/history" element={<ExecutionHistoryPage />} />
            <Route path="/logs" element={<ErrorLogsPage />} />
            <Route path="*" element={<NotFoundPage />} />
          </Routes>
        </main>
      </div>
    </div>
  )
}

function Brand() {
  return (
    <div className="flex items-center gap-3 px-6 pt-7">
      <div className="grid h-10 w-10 place-items-center rounded-xl bg-teal-400 text-[#10233f]">
        <Activity size={21} strokeWidth={2.5} />
      </div>
      <div>
        <p className="text-sm font-bold tracking-wide">Creare Mind</p>
        <p className="mt-0.5 text-[10px] font-semibold uppercase tracking-[0.17em] text-slate-400">
          Standup automation
        </p>
      </div>
    </div>
  )
}

function NavigationItem({ item, onNavigate, mobile = false }) {
  const Icon = item.icon
  return (
    <NavLink
      to={item.to}
      end={item.to === '/'}
      onClick={onNavigate}
      className={({ isActive }) =>
        `flex items-center gap-3 rounded-xl px-3 py-3 text-sm font-medium transition-colors ${
          isActive
            ? 'bg-white/10 text-white shadow-sm'
            : 'text-slate-300 hover:bg-white/5 hover:text-white'
        } ${mobile ? 'min-h-11' : ''}`
      }
    >
      <Icon size={18} />
      <span>{item.label}</span>
    </NavLink>
  )
}

function PageIntro({ eyebrow, title, description, action }) {
  return (
    <div className="mb-7 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
      <div>
        <p className="text-xs font-semibold uppercase tracking-[0.15em] text-teal-700">
          {eyebrow}
        </p>
        <h2 className="mt-2 text-2xl font-bold tracking-tight text-[#10233f] sm:text-3xl">
          {title}
        </h2>
        <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-500">
          {description}
        </p>
      </div>
      {action}
    </div>
  )
}

function Button({
  children,
  onClick,
  type = 'button',
  variant = 'primary',
  disabled = false,
  className = '',
}) {
  const style =
    variant === 'primary'
      ? 'bg-[#17365f] text-white hover:bg-[#214775] disabled:bg-slate-300'
      : variant === 'danger'
        ? 'border border-rose-200 bg-white text-rose-700 hover:bg-rose-50 disabled:opacity-50'
        : variant === 'success'
          ? 'bg-teal-600 text-white hover:bg-teal-700 disabled:bg-slate-300'
          : 'border border-slate-200 bg-white text-slate-700 hover:bg-slate-50 disabled:opacity-50'

  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled}
      className={`inline-flex min-h-10 items-center justify-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold shadow-sm transition-colors focus:outline-none focus:ring-4 focus:ring-teal-100 disabled:cursor-not-allowed ${style} ${className}`}
    >
      {children}
    </button>
  )
}

function IconButton({ label, onClick, loading = false }) {
  return (
    <Button variant="secondary" onClick={onClick} disabled={loading}>
      <RefreshCw size={15} className={loading ? 'animate-spin' : ''} />
      {label}
    </Button>
  )
}

function Alert({ type = 'error', children, onDismiss }) {
  const styles =
    type === 'success'
      ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
      : 'border-rose-200 bg-rose-50 text-rose-800'
  const Icon = type === 'success' ? CheckCircle2 : TriangleAlert
  return (
    <div className={`mb-5 flex items-start gap-3 rounded-xl border px-4 py-3 text-sm ${styles}`}>
      <Icon size={17} className="mt-0.5 shrink-0" />
      <div className="flex-1">{children}</div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss message"
          className="rounded p-0.5 opacity-70 hover:opacity-100"
        >
          <X size={15} />
        </button>
      )}
    </div>
  )
}

function LoadingState({ label = 'Loading data from the backend…' }) {
  return (
    <div className="flex min-h-40 items-center justify-center gap-3 text-sm text-slate-500">
      <LoaderCircle size={19} className="animate-spin text-teal-600" />
      {label}
    </div>
  )
}

function EmptyState({ title, message, action }) {
  return (
    <div className="flex min-h-48 flex-col items-center justify-center px-6 py-10 text-center">
      <div className="grid h-12 w-12 place-items-center rounded-2xl bg-slate-100 text-slate-500">
        <FileText size={22} />
      </div>
      <h3 className="mt-4 font-semibold text-slate-800">{title}</h3>
      <p className="mt-1 max-w-md text-sm leading-6 text-slate-500">{message}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

function StatusBadge({ status }) {
  const palettes = {
    completed: 'bg-emerald-50 text-emerald-700 ring-emerald-200',
    completed_with_errors: 'bg-amber-50 text-amber-700 ring-amber-200',
    failed: 'bg-rose-50 text-rose-700 ring-rose-200',
    blocked: 'bg-rose-50 text-rose-700 ring-rose-200',
    in_progress: 'bg-blue-50 text-blue-700 ring-blue-200',
    pending: 'bg-amber-50 text-amber-700 ring-amber-200',
    processed: 'bg-emerald-50 text-emerald-700 ring-emerald-200',
    sample: 'bg-slate-100 text-slate-600 ring-slate-200',
    pending_approval: 'bg-amber-50 text-amber-700 ring-amber-200',
    approved: 'bg-blue-50 text-blue-700 ring-blue-200',
    retrying: 'bg-amber-50 text-amber-700 ring-amber-200',
    simulated_sent: 'bg-emerald-50 text-emerald-700 ring-emerald-200',
    rejected: 'bg-slate-100 text-slate-600 ring-slate-200',
  }
  const label = (status || 'unknown').replaceAll('_', ' ')
  return (
    <span
      className={`inline-flex whitespace-nowrap rounded-full px-2.5 py-1 text-[11px] font-semibold capitalize ring-1 ring-inset ${
        palettes[status] || 'bg-slate-100 text-slate-600 ring-slate-200'
      }`}
    >
      {label}
    </span>
  )
}

function Panel({ title, description, action, children, className = '' }) {
  return (
    <section className={`rounded-2xl border border-slate-200 bg-white shadow-sm ${className}`}>
      {(title || action) && (
        <div className="flex items-start justify-between gap-3 border-b border-slate-100 px-5 py-4">
          <div>
            {title && <h3 className="font-semibold text-[#10233f]">{title}</h3>}
            {description && <p className="mt-1 text-xs text-slate-500">{description}</p>}
          </div>
          {action}
        </div>
      )}
      {children}
    </section>
  )
}

function MetricCard({ label, value, caption, icon: Icon, accent }) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            {label}
          </p>
          <p className="mt-3 text-3xl font-bold tracking-tight text-[#10233f]">
            {value}
          </p>
        </div>
        <div className={`rounded-xl p-2.5 ${accent}`}>
          <Icon size={19} />
        </div>
      </div>
      <p className="mt-3 text-xs text-slate-500">{caption}</p>
    </div>
  )
}

function formatDate(value) {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })
}

function DashboardPage() {
  const navigate = useNavigate()
  const [digest, setDigest] = useState(null)
  const [updates, setUpdates] = useState([])
  const [execution, setExecution] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [latest, updateResult, history] = await Promise.all([
        getLatestDigest(),
        getEmployeeUpdates(10),
        getWorkflowHistory(1),
      ])
      setDigest(latest)
      setUpdates(updateResult.events)
      setExecution(history.records[0] || null)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const metrics = [
    {
      label: 'Total employees',
      value: digest ? digest.total_employees : '—',
      caption: 'From the latest generated digest',
      icon: Users,
      accent: 'bg-blue-50 text-blue-700',
    },
    {
      label: 'Completed tasks',
      value: digest ? digest.completed_task_count : '—',
      caption: 'Reported as completed',
      icon: CheckCircle2,
      accent: 'bg-emerald-50 text-emerald-700',
    },
    {
      label: 'Ongoing tasks',
      value: digest ? digest.ongoing_task_count : '—',
      caption: 'Currently in progress',
      icon: Activity,
      accent: 'bg-sky-50 text-sky-700',
    },
    {
      label: 'Blocked tasks',
      value: digest ? digest.blocked_task_count : '—',
      caption: 'Reported as blocked',
      icon: TriangleAlert,
      accent: 'bg-rose-50 text-rose-700',
    },
  ]

  return (
    <>
      <PageIntro
        eyebrow="Team pulse"
        title="Good day. Here’s the latest."
        description="A live view of employee updates and the latest automation run."
        action={<IconButton label="Refresh" onClick={load} loading={loading} />}
      />
      {error && <Alert>{error}</Alert>}
      {loading ? (
        <LoadingState />
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {metrics.map((metric) => (
              <MetricCard key={metric.label} {...metric} />
            ))}
          </div>

          <div className="mt-6 grid gap-5 xl:grid-cols-[1.65fr_1fr]">
            <Panel
              title="Recent employee updates"
              description="Sample updates and submissions stored by the backend"
              action={
                <button
                  type="button"
                  onClick={() => navigate('/updates')}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-teal-700 hover:text-teal-800"
                >
                  View all <ArrowUpRight size={14} />
                </button>
              }
            >
              {updates.length === 0 ? (
                <EmptyState
                  title="No updates available"
                  message="Submit an update or check the backend connection."
                />
              ) : (
                <div className="divide-y divide-slate-100">
                  {updates.slice(0, 5).map((update) => (
                    <div
                      key={update.event_id}
                      className="flex items-start justify-between gap-4 px-5 py-4"
                    >
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <p className="truncate text-sm font-semibold text-slate-800">
                            {update.employee_name}
                          </p>
                          <StatusBadge status={update.status} />
                        </div>
                        <p className="mt-1 truncate text-xs text-slate-500">
                          {update.completed_tasks?.[0] ||
                            update.ongoing_tasks?.[0] ||
                            update.blockers?.[0] ||
                            'No task details reported'}
                        </p>
                      </div>
                      <span className="shrink-0 text-[11px] text-slate-400">
                        {formatDate(update.timestamp)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </Panel>

            <Panel title="Latest automation execution" description="Most recent persisted run">
              {execution ? (
                <div className="p-5">
                  <div className="flex items-center justify-between gap-3">
                    <div>
                      <p className="text-xs text-slate-500">Execution #{execution.id}</p>
                      <p className="mt-1 text-sm font-semibold text-slate-800">
                        {formatDate(execution.completed_at || execution.executed_at)}
                      </p>
                    </div>
                    <StatusBadge status={execution.status} />
                  </div>
                  <div className="mt-5 grid grid-cols-2 gap-3">
                    <MiniStat label="Valid events" value={execution.valid_event_count} />
                    <MiniStat label="Invalid events" value={execution.invalid_event_count} />
                  </div>
                  <button
                    type="button"
                    onClick={() => navigate('/history')}
                    className="mt-5 inline-flex items-center gap-1 text-xs font-semibold text-teal-700 hover:text-teal-800"
                  >
                    Open execution history <ArrowUpRight size={14} />
                  </button>
                </div>
              ) : (
                <EmptyState
                  title="No execution yet"
                  message="Generate a digest to create the first execution record."
                  action={
                    <Button onClick={() => navigate('/digest')}>
                      <Zap size={15} /> Generate digest
                    </Button>
                  }
                />
              )}
            </Panel>
          </div>

          {digest && (
            <div className="mt-5 rounded-2xl border border-teal-100 bg-teal-50/70 p-5">
              <div className="flex items-start gap-3">
                <div className="rounded-xl bg-white p-2 text-teal-700 shadow-sm">
                  <Gauge size={18} />
                </div>
                <div>
                  <p className="text-sm font-semibold text-[#10233f]">
                    Latest team summary
                  </p>
                  <p className="mt-1 text-sm leading-6 text-slate-600">
                    {digest.overall_team_progress_summary}
                  </p>
                </div>
              </div>
            </div>
          )}
        </>
      )}
    </>
  )
}

function MiniStat({ label, value }) {
  return (
    <div className="rounded-xl bg-slate-50 p-3">
      <p className="text-[11px] text-slate-500">{label}</p>
      <p className="mt-1 text-lg font-bold text-[#10233f]">{value ?? '—'}</p>
    </div>
  )
}

function EmployeeUpdatesPage() {
  const [events, setEvents] = useState([])
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [form, setForm] = useState({
    employee_name: '',
    completed_tasks: '',
    ongoing_tasks: '',
    blockers: '',
    status: 'in_progress',
  })

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const result = await getEmployeeUpdates(200)
      setEvents(result.events)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const change = (field) => (event) => {
    setForm((current) => ({ ...current, [field]: event.target.value }))
  }

  const onSubmit = async (event) => {
    event.preventDefault()
    setError('')
    setSuccess('')
    if (!form.employee_name.trim()) {
      setError('Enter an employee name before submitting.')
      return
    }
    if (!form.status) {
      setError('Choose an update status.')
      return
    }
    setSaving(true)
    try {
      const response = await submitEmployeeUpdate({
        employee_name: form.employee_name.trim(),
        completed_tasks: parseTaskList(form.completed_tasks),
        ongoing_tasks: parseTaskList(form.ongoing_tasks),
        blockers: parseTaskList(form.blockers),
        status: form.status,
      })
      setSuccess(
        `${response.event.employee_name}'s update was saved and will be included in the next digest.`,
      )
      setForm({
        employee_name: '',
        completed_tasks: '',
        ongoing_tasks: '',
        blockers: '',
        status: 'in_progress',
      })
      await load()
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <>
      <PageIntro
        eyebrow="Team input"
        title="Employee updates"
        description="Sample records come from the project JSON file. New submissions are saved to SQLite and queued for the next workflow run."
      />
      {error && <Alert onDismiss={() => setError('')}>{error}</Alert>}
      {success && <Alert type="success" onDismiss={() => setSuccess('')}>{success}</Alert>}

      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1.4fr)_minmax(340px,0.8fr)]">
        <Panel
          title="Update register"
          description={`${events.length} updates returned by the backend`}
          action={<IconButton label="Refresh" onClick={load} loading={loading} />}
        >
          {loading ? (
            <LoadingState />
          ) : events.length === 0 ? (
            <EmptyState title="No updates found" message="The backend returned no employee updates." />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[700px] text-left text-sm">
                <thead className="bg-slate-50 text-[11px] uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-5 py-3 font-semibold">Employee / source</th>
                    <th className="px-4 py-3 font-semibold">Progress</th>
                    <th className="px-4 py-3 font-semibold">Status</th>
                    <th className="px-4 py-3 font-semibold">Updated</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {events.map((event) => (
                    <tr key={event.event_id} className="align-top hover:bg-slate-50/70">
                      <td className="px-5 py-4">
                        <p className="font-semibold text-slate-800">{event.employee_name}</p>
                        <p className="mt-1 text-[11px] text-slate-400">
                          {event.source === 'sample'
                            ? 'Project sample'
                            : `Submitted · ${event.processing_status}`}
                        </p>
                      </td>
                      <td className="max-w-[280px] px-4 py-4 text-xs leading-5 text-slate-600">
                        <p>{event.completed_tasks?.length || 0} completed · {event.ongoing_tasks?.length || 0} ongoing</p>
                        {event.blockers?.length > 0 && (
                          <p className="mt-1 text-rose-700">{event.blockers.join('; ')}</p>
                        )}
                      </td>
                      <td className="px-4 py-4"><StatusBadge status={event.status} /></td>
                      <td className="whitespace-nowrap px-4 py-4 text-xs text-slate-500">
                        {formatDate(event.timestamp)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Panel>

        <Panel
          title="Add employee update"
          description="Submissions are stored locally; nothing is sent externally."
        >
          <form onSubmit={onSubmit} className="space-y-4 p-5">
            <FormField label="Employee name" required>
              <input
                value={form.employee_name}
                onChange={change('employee_name')}
                className="form-input"
                placeholder="e.g. Morgan Example"
                maxLength={100}
                required
              />
            </FormField>
            <FormField label="Completed tasks">
              <textarea
                value={form.completed_tasks}
                onChange={change('completed_tasks')}
                className="form-input min-h-20 resize-y"
                placeholder="One task per line"
                rows={2}
              />
            </FormField>
            <FormField label="Ongoing tasks">
              <textarea
                value={form.ongoing_tasks}
                onChange={change('ongoing_tasks')}
                className="form-input min-h-20 resize-y"
                placeholder="One task per line"
                rows={2}
              />
            </FormField>
            <FormField label="Blockers">
              <textarea
                value={form.blockers}
                onChange={change('blockers')}
                className="form-input min-h-20 resize-y"
                placeholder="One blocker per line, if any"
                rows={2}
              />
            </FormField>
            <FormField label="Status" required>
              <select
                value={form.status}
                onChange={change('status')}
                className="form-input"
                required
              >
                <option value="completed">Completed</option>
                <option value="in_progress">In progress</option>
                <option value="blocked">Blocked</option>
              </select>
            </FormField>
            <Button type="submit" disabled={saving} className="w-full">
              {saving ? <LoaderCircle size={16} className="animate-spin" /> : <Plus size={16} />}
              {saving ? 'Saving update…' : 'Save update'}
            </Button>
          </form>
        </Panel>
      </div>
    </>
  )
}

function parseTaskList(value) {
  return value
    .split(/\r?\n/)
    .map((task) => task.trim())
    .filter(Boolean)
}

function FormField({ label, required, children }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-xs font-semibold text-slate-700">
        {label} {required && <span className="text-rose-500">*</span>}
      </span>
      {children}
    </label>
  )
}

function DailyDigestPage() {
  const [digest, setDigest] = useState(null)
  const [loading, setLoading] = useState(true)
  const [running, setRunning] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [notification, setNotification] = useState(null)
  const [previewing, setPreviewing] = useState(false)
  const [approvalBusy, setApprovalBusy] = useState(false)
  const [simulatedFailures, setSimulatedFailures] = useState('0')

  const loadLatest = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      setDigest(await getLatestDigest())
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadLatest()
  }, [loadLatest])

  const generate = async () => {
    setRunning(true)
    setError('')
    setNotice('')
    setNotification(null)
    try {
      const result = await runWorkflow()
      setDigest(result.digest)
      setNotice(
        `Workflow ${result.status.replaceAll('_', ' ')}: ${result.valid_event_count} valid and ${result.invalid_event_count} invalid events.`,
      )
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setRunning(false)
    }
  }

  const download = () => {
    if (!digest) return
    const file = new Blob([JSON.stringify(digest, null, 2)], {
      type: 'application/json',
    })
    const url = URL.createObjectURL(file)
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = `daily-digest-${digest.generation_date || 'latest'}.json`
    document.body.appendChild(anchor)
    anchor.click()
    anchor.remove()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  }

  const createPreview = async () => {
    setPreviewing(true)
    setError('')
    try {
      setNotification(await previewNotification())
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setPreviewing(false)
    }
  }

  const decide = async (approved) => {
    if (!notification) return
    setApprovalBusy(true)
    setError('')
    try {
      const result = await updateNotificationApproval({
        notification_id: notification.notification_id,
        approved,
        max_attempts: 3,
        simulated_failure_attempts: approved ? Number(simulatedFailures) : 0,
      })
      setNotification(result)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setApprovalBusy(false)
    }
  }

  return (
    <>
      <PageIntro
        eyebrow="Automation"
        title="Daily digest"
        description="Run the existing Python workflow, review its generated summary, then download or preview a simulated notification."
        action={
          <Button onClick={generate} disabled={running}>
            {running ? <LoaderCircle size={16} className="animate-spin" /> : <Zap size={16} />}
            {running ? 'Generating…' : 'Generate digest'}
          </Button>
        }
      />
      {error && <Alert onDismiss={() => setError('')}>{error}</Alert>}
      {notice && <Alert type="success" onDismiss={() => setNotice('')}>{notice}</Alert>}
      {loading ? (
        <LoadingState />
      ) : digest ? (
        <>
          <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-teal-700">
                Generated {formatDate(digest.generation_date)}
              </p>
              <h3 className="mt-1 text-lg font-bold text-[#10233f]">
                {digest.title}
              </h3>
            </div>
            <Button variant="secondary" onClick={download}>
              <ArrowDownToLine size={16} /> Download JSON
            </Button>
          </div>
          <DigestContent digest={digest} />
        </>
      ) : (
        <Panel>
          <EmptyState
            title="No digest has been generated"
            message="Generate a digest to run the Python workflow and display its actual output."
            action={
              <Button onClick={generate} disabled={running}>
                {running ? <LoaderCircle size={16} className="animate-spin" /> : <Zap size={16} />}
                {running ? 'Generating…' : 'Generate digest'}
              </Button>
            }
          />
        </Panel>
      )}

      <Panel
        title="Mock notification"
        description="Preview does not approve or send anything. Approval runs only the local simulator."
        className="mt-6"
      >
        <div className="flex flex-col gap-4 p-5 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-start gap-3">
            <div className="rounded-xl bg-blue-50 p-2.5 text-blue-700">
              <BellRing size={18} />
            </div>
            <div>
              <p className="text-sm font-semibold text-slate-800">
                Manager notification simulation
              </p>
              <p className="mt-1 text-xs leading-5 text-slate-500">
                A human decision is required. No email or external message is sent.
              </p>
            </div>
          </div>
          <Button
            variant="secondary"
            onClick={createPreview}
            disabled={!digest || previewing}
          >
            {previewing ? <LoaderCircle size={15} className="animate-spin" /> : <BellRing size={15} />}
            {previewing ? 'Creating preview…' : 'Preview notification'}
          </Button>
        </div>
        {notification && (
          <div className="border-t border-slate-100 bg-slate-50/70 p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="text-sm font-semibold text-slate-800">
                  Preview status <StatusBadge status={notification.status} />
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  {notification.recipient} · {notification.notification_id}
                </p>
              </div>
              {notification.status === 'pending_approval' && (
                <div className="flex flex-wrap items-center gap-2">
                  <label className="flex items-center gap-2 text-xs text-slate-600">
                    Simulate temporary failures
                    <select
                      className="rounded-lg border border-slate-200 bg-white px-2 py-2"
                      value={simulatedFailures}
                      onChange={(event) => setSimulatedFailures(event.target.value)}
                    >
                      {[0, 1, 2, 3].map((count) => (
                        <option key={count} value={count}>{count}</option>
                      ))}
                    </select>
                  </label>
                  <Button
                    variant="success"
                    onClick={() => decide(true)}
                    disabled={approvalBusy}
                  >
                    {approvalBusy ? <LoaderCircle size={15} className="animate-spin" /> : <CheckCircle2 size={15} />}
                    Approve simulation
                  </Button>
                  <Button
                    variant="danger"
                    onClick={() => decide(false)}
                    disabled={approvalBusy}
                  >
                    Reject
                  </Button>
                </div>
              )}
            </div>
            {notification.attempts?.length > 0 && (
              <div className="mt-4 flex flex-wrap gap-2">
                {notification.attempts.map((attempt) => (
                  <span
                    key={attempt.attempt_number}
                    className={`rounded-lg px-3 py-2 text-xs ${
                      attempt.success
                        ? 'bg-emerald-100 text-emerald-800'
                        : 'bg-amber-100 text-amber-800'
                    }`}
                  >
                    Attempt {attempt.attempt_number}/{attempt.max_attempts}:{' '}
                    {attempt.result.replaceAll('_', ' ')}
                  </span>
                ))}
              </div>
            )}
            {notification.final_failure_details && (
              <p className="mt-3 text-sm text-rose-700">
                {notification.final_failure_details.message}
              </p>
            )}
          </div>
        )}
      </Panel>
    </>
  )
}

function DigestContent({ digest }) {
  const metrics = [
    ['Employees', digest.total_employees],
    ['Completed', digest.completed_task_count],
    ['Ongoing', digest.ongoing_task_count],
    ['Blocked', digest.blocked_task_count],
  ]
  return (
    <>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {metrics.map(([label, value]) => (
          <div key={label} className="rounded-xl border border-slate-200 bg-white px-4 py-3">
            <p className="text-xs text-slate-500">{label}</p>
            <p className="mt-1 text-2xl font-bold text-[#10233f]">{value}</p>
          </div>
        ))}
      </div>
      <div className="mt-5 grid gap-5 xl:grid-cols-[1.4fr_0.8fr]">
        <Panel title="Employee-wise progress" description="Generated directly from validated updates">
          {digest.employee_progress?.length ? (
            <div className="divide-y divide-slate-100">
              {digest.employee_progress.map((employee) => (
                <div key={employee.employee_name} className="px-5 py-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h4 className="text-sm font-semibold text-slate-800">
                      {employee.employee_name}
                    </h4>
                    <span className="text-[11px] text-slate-500">
                      {employee.completed_tasks.length} completed ·{' '}
                      {employee.ongoing_tasks.length} ongoing ·{' '}
                      {employee.blocked_tasks.length} blocked
                    </span>
                  </div>
                  <ul className="mt-2 space-y-1">
                    {employee.progress_summary.map((line) => (
                      <li key={line} className="text-xs leading-5 text-slate-600">
                        {line}
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          ) : (
            <EmptyState title="No employee progress" message="The latest run contained no new valid updates." />
          )}
        </Panel>
        <div className="space-y-5">
          <Panel title="Reported blockers">
            {digest.identified_blockers?.length ? (
              <div className="space-y-3 p-5">
                {digest.identified_blockers.map((item, index) => (
                  <div key={`${item.employee_name}-${index}`} className="rounded-xl border border-rose-100 bg-rose-50/70 p-4">
                    <p className="text-sm font-medium leading-5 text-rose-900">{item.blocker}</p>
                    <p className="mt-2 text-xs font-semibold text-rose-700">Assigned to {item.employee_name}</p>
                  </div>
                ))}
              </div>
            ) : (
              <p className="p-5 text-sm text-slate-500">No blockers were reported.</p>
            )}
          </Panel>
          <Panel title="Overall team progress">
            <p className="p-5 text-sm leading-6 text-slate-600">
              {digest.overall_team_progress_summary}
            </p>
          </Panel>
        </div>
      </div>
    </>
  )
}

function ExecutionHistoryPage() {
  const [records, setRecords] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const navigate = useNavigate()

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const result = await getWorkflowHistory(100)
      setRecords(result.records)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  return (
    <>
      <PageIntro
        eyebrow="Audit trail"
        title="Execution history"
        description="Workflow runs retrieved from the backend's SQLite execution table."
        action={<IconButton label="Refresh" onClick={load} loading={loading} />}
      />
      {error && <Alert>{error}</Alert>}
      <Panel title="Workflow runs" description={`${records.length} stored executions`}>
        {loading ? (
          <LoadingState />
        ) : records.length === 0 ? (
          <EmptyState
            title="No executions recorded"
            message="Run the workflow to create a persisted history record."
            action={<Button onClick={() => navigate('/digest')}><Zap size={15} /> Go to digest</Button>}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-sm">
              <thead className="bg-slate-50 text-[11px] uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3 font-semibold">Execution</th>
                  <th className="px-4 py-3 font-semibold">Started</th>
                  <th className="px-4 py-3 font-semibold">Status</th>
                  <th className="px-4 py-3 font-semibold">Valid</th>
                  <th className="px-4 py-3 font-semibold">Invalid</th>
                  <th className="px-4 py-3 font-semibold">Completed</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {records.map((record) => (
                  <tr key={record.id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-4 font-semibold text-[#10233f]">#{record.id}</td>
                    <td className="whitespace-nowrap px-4 py-4 text-xs text-slate-600">{formatDate(record.started_at || record.executed_at)}</td>
                    <td className="px-4 py-4"><StatusBadge status={record.status} /></td>
                    <td className="px-4 py-4 text-slate-700">{record.valid_event_count}</td>
                    <td className="px-4 py-4 text-slate-700">{record.invalid_event_count}</td>
                    <td className="whitespace-nowrap px-4 py-4 text-xs text-slate-600">{formatDate(record.completed_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </>
  )
}

function ErrorLogsPage() {
  const [entries, setEntries] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [filter, setFilter] = useState('ALL')

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const result = await getWorkflowLogs(200)
      setEntries(result.entries)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const filteredEntries = useMemo(
    () => entries.filter((entry) => filter === 'ALL' || entry.level === filter),
    [entries, filter],
  )
  const errors = entries.filter((entry) => entry.level === 'ERROR').length
  const warnings = entries.filter((entry) => entry.level === 'WARNING').length

  return (
    <>
      <PageIntro
        eyebrow="Operations"
        title="Error logs"
        description="Recent redacted application log entries, including validation, duplicates, and simulated retry outcomes."
        action={<IconButton label="Refresh logs" onClick={load} loading={loading} />}
      />
      {error && <Alert>{error}</Alert>}
      <div className="mb-5 grid gap-3 sm:grid-cols-3">
        <MiniStatCard label="Recent entries" value={entries.length} />
        <MiniStatCard label="Warnings" value={warnings} tone="amber" />
        <MiniStatCard label="Errors" value={errors} tone="rose" />
      </div>
      <Panel
        title="Application events"
        description="Newest entries appear first"
        action={
          <select
            value={filter}
            onChange={(event) => setFilter(event.target.value)}
            className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700"
            aria-label="Filter logs by severity"
          >
            <option value="ALL">All levels</option>
            <option value="ERROR">Errors</option>
            <option value="WARNING">Warnings</option>
            <option value="INFO">Information</option>
          </select>
        }
      >
        {loading ? (
          <LoadingState />
        ) : filteredEntries.length === 0 ? (
          <EmptyState
            title="No matching log entries"
            message="The backend returned no entries for this filter."
          />
        ) : (
          <div className="divide-y divide-slate-100">
            {filteredEntries.map((entry, index) => (
              <div key={`${entry.timestamp}-${index}`} className="flex gap-3 px-5 py-4">
                <span
                  className={`mt-0.5 h-fit rounded-md px-2 py-1 text-[10px] font-bold ${
                    entry.level === 'ERROR'
                      ? 'bg-rose-100 text-rose-800'
                      : entry.level === 'WARNING'
                        ? 'bg-amber-100 text-amber-800'
                        : 'bg-slate-100 text-slate-600'
                  }`}
                >
                  {entry.level}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="break-words text-sm text-slate-800">{entry.message}</p>
                  <p className="mt-1 break-all text-[11px] text-slate-400">
                    {entry.logger} · {formatDate(entry.timestamp)}
                  </p>
                </div>
              </div>
            ))}
          </div>
        )}
      </Panel>
    </>
  )
}

function MiniStatCard({ label, value, tone = 'blue' }) {
  const colors = {
    blue: 'text-blue-700 bg-blue-50',
    amber: 'text-amber-700 bg-amber-50',
    rose: 'text-rose-700 bg-rose-50',
  }
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4">
      <p className="text-xs text-slate-500">{label}</p>
      <p className={`mt-2 inline-flex rounded-lg px-2.5 py-1 text-lg font-bold ${colors[tone]}`}>
        {value}
      </p>
    </div>
  )
}

function NotFoundPage() {
  const navigate = useNavigate()
  return (
    <Panel>
      <EmptyState
        title="Page not found"
        message="This dashboard route does not exist."
        action={<Button onClick={() => navigate('/')}><LayoutDashboard size={15} /> Back to dashboard</Button>}
      />
    </Panel>
  )
}
