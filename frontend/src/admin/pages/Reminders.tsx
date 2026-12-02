import React, { useState, useEffect, useCallback, useMemo } from 'react'
import {
  BellRing, CheckCircle2, AlertTriangle, Clock, XCircle,
  MessageSquare, Mail, Smartphone, Pause, Play,
  RefreshCw, Search, Filter, Calendar, FileText, Send, User,
  ChevronLeft, ChevronRight, ArrowLeft, ArrowRight, Building2,
  ShieldCheck, AlertCircle
} from 'lucide-react'
import AdminStatCard from '../components/AdminStatCard'
import StatusBadge from '../components/StatusBadge'
import AdminButton from '../components/AdminButton'
import AdminConfirmDialog from '../components/AdminConfirmDialog'
import {
  adminApi,
  type RemindersData,
  type ReminderRecentJob,
  type ReminderOrgActivity
} from '../services/adminApi'

const INITIAL_DATA: RemindersData = {
  totalJobs: 0,
  sentCount: 0,
  failedCount: 0,
  pendingCount: 0,
  blockedCount: 0,
  automaticRemindersActive: true,
  stats: {
    total: 0,
    proposed: 0,
    approved: 0,
    scheduled: 0,
    dispatched: 0,
    blocked: 0,
    rejected: 0,
    failed: 0,
  },
  channelBreakdown: [
    { channel: 'Email', sent: 0, failed: 0 },
    { channel: 'WhatsApp', sent: 0, failed: 0 },
    { channel: 'SMS', sent: 0, failed: 0 },
  ],
  orgActivity: [],
  recentJobs: [],
  isLiveApiData: true,
}

export default function Reminders() {
  // Step navigation: null = Step 1 (Organization List), string = Step 2 (Selected Org Tracking)
  const [selectedOrgId, setSelectedOrgId] = useState<string | null>(() => {
    return new URLSearchParams(window.location.search).get('org_id')
  })

  // Global overview data (all orgs list and global stats)
  const [globalData, setGlobalData] = useState<RemindersData>(INITIAL_DATA)
  const [globalLoading, setGlobalLoading] = useState(true)

  // Organization-specific tracking data (Step 2)
  const [orgData, setOrgData] = useState<RemindersData | null>(null)
  const [orgLoading, setOrgLoading] = useState(false)

  const [isRefreshing, setIsRefreshing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [toastMsg, setToastMsg] = useState<string | null>(null)

  // Modals & Action states
  const [toggleAutoModal, setToggleAutoModal] = useState(false)
  const [isTogglingAuto, setIsTogglingAuto] = useState(false)
  const [targetOrgToggle, setTargetOrgToggle] = useState<{ id: string; name: string; current: 'active' | 'paused' } | null>(null)
  const [isTogglingOrg, setIsTogglingOrg] = useState(false)

  // Step 1: Organizations list search
  const [orgSearch, setOrgSearch] = useState('')

  // Step 2: Reminder history search, filter, pagination
  const [jobSearch, setJobSearch] = useState('')
  const [jobStatusFilter, setJobStatusFilter] = useState<string>('all')
  const [currentPage, setCurrentPage] = useState(1)
  const pageSize = 10

  // Keep state synced with browser history (back/forward)
  useEffect(() => {
    const handlePopState = () => {
      const q = new URLSearchParams(window.location.search).get('org_id')
      setSelectedOrgId(q)
    }
    window.addEventListener('popstate', handlePopState)
    return () => window.removeEventListener('popstate', handlePopState)
  }, [])

  // Fetch global organizations activity (Step 1)
  const fetchGlobalReminders = useCallback(async () => {
    try {
      const res = await adminApi.getReminders()
      setGlobalData(res)
      setError(null)
    } catch (err: any) {
      setError(err?.message || 'Failed to load live reminder telemetry from database.')
    } finally {
      setGlobalLoading(false)
      setIsRefreshing(false)
    }
  }, [])

  // Fetch selected organization's dedicated reminders (Step 2)
  const fetchOrgReminders = useCallback(async (orgId: string) => {
    setOrgLoading(true)
    try {
      const res = await adminApi.getReminders(orgId)
      setOrgData(res)
      setError(null)
    } catch (err: any) {
      setError(err?.message || `Failed to load reminder telemetry for organization ${orgId}.`)
    } finally {
      setOrgLoading(false)
      setIsRefreshing(false)
    }
  }, [])

  // Initial load
  useEffect(() => {
    fetchGlobalReminders()
  }, [fetchGlobalReminders])

  // When selectedOrgId changes, load organization details
  useEffect(() => {
    if (selectedOrgId) {
      fetchOrgReminders(selectedOrgId)
      setCurrentPage(1)
      setJobSearch('')
      setJobStatusFilter('all')
    } else {
      setOrgData(null)
    }
  }, [selectedOrgId, fetchOrgReminders])

  // Navigation handlers
  const handleSelectOrg = (orgId: string) => {
    setSelectedOrgId(orgId)
    const url = new URL(window.location.href)
    url.searchParams.set('org_id', orgId)
    window.history.pushState({}, '', url.toString())
  }

  const handleBackToOrgs = () => {
    setSelectedOrgId(null)
    setOrgData(null)
    const url = new URL(window.location.href)
    url.searchParams.delete('org_id')
    window.history.pushState({}, '', url.toString())
  }

  const handleRefresh = async () => {
    setIsRefreshing(true)
    if (selectedOrgId) {
      await Promise.all([fetchGlobalReminders(), fetchOrgReminders(selectedOrgId)])
    } else {
      await fetchGlobalReminders()
    }
  }

  // Global auto reminders toggle
  const handleToggleAuto = async (reason?: string) => {
    setIsTogglingAuto(true)
    try {
      const res = await adminApi.toggleAutoReminders(reason)
      setGlobalData((prev) => ({ ...prev, automaticRemindersActive: res.automaticRemindersActive }))
      if (orgData) {
        setOrgData((prev) => prev ? ({ ...prev, automaticRemindersActive: res.automaticRemindersActive }) : null)
      }
      setToastMsg(res.detail)
      setToggleAutoModal(false)
      await fetchGlobalReminders()
    } catch (err: any) {
      setToastMsg(`Failed to toggle cron: ${err?.message || 'Error'}`)
    } finally {
      setIsTogglingAuto(false)
      setTimeout(() => setToastMsg(null), 5000)
    }
  }

  // Per-organization pause/resume toggle
  const handleToggleOrgReminders = async (reason?: string) => {
    if (!targetOrgToggle) return
    const { id, current } = targetOrgToggle
    const nextAction = current === 'active' ? 'pause' : 'resume'
    setIsTogglingOrg(true)
    try {
      const res = await adminApi.toggleOrgReminders(id, nextAction, reason)
      setToastMsg(res.detail)
      setTargetOrgToggle(null)
      await fetchGlobalReminders()
      if (selectedOrgId === id) {
        await fetchOrgReminders(id)
      }
    } catch (err: any) {
      setToastMsg(`Failed to update organization reminders: ${err?.message || 'Error'}`)
    } finally {
      setIsTogglingOrg(false)
      setTimeout(() => setToastMsg(null), 5000)
    }
  }

  // Current selected organization details from global list
  const currentSelectedOrg: ReminderOrgActivity | undefined = useMemo(() => {
    if (!selectedOrgId) return undefined
    return (globalData.orgActivity || []).find((o) => o.organizationId === selectedOrgId)
  }, [globalData.orgActivity, selectedOrgId])

  // Filter organizations in Step 1
  const filteredOrganizations = useMemo(() => {
    return (globalData.orgActivity || []).filter((org) => {
      if (!orgSearch.trim()) return true
      const q = orgSearch.toLowerCase().trim()
      return org.organizationName.toLowerCase().includes(q) || org.organizationId.toLowerCase().includes(q)
    })
  }, [globalData.orgActivity, orgSearch])

  // Filter jobs in Step 2 (strictly for the selected organization)
  const activeOrgJobs = orgData?.recentJobs || []
  const filteredJobs = useMemo(() => {
    return activeOrgJobs.filter((job) => {
      if (jobStatusFilter !== 'all' && job.status !== jobStatusFilter) {
        return false
      }
      if (!jobSearch.trim()) return true
      const q = jobSearch.toLowerCase().trim()
      return (
        job.customerName.toLowerCase().includes(q) ||
        (job.customerEmail && job.customerEmail.toLowerCase().includes(q)) ||
        (job.recipient && job.recipient.toLowerCase().includes(q)) ||
        job.invoiceNumber.toLowerCase().includes(q)
      )
    })
  }, [activeOrgJobs, jobStatusFilter, jobSearch])

  const totalPages = Math.max(1, Math.ceil(filteredJobs.length / pageSize))
  const paginatedJobs = useMemo(() => {
    const start = (currentPage - 1) * pageSize
    return filteredJobs.slice(start, start + pageSize)
  }, [filteredJobs, currentPage, pageSize])

  // Stats calculation for selected organization (Requirement 3: total, sent, failed, pending, scheduled)
  const orgStats = useMemo(() => {
    if (!orgData) {
      return { total: 0, sent: 0, failed: 0, pending: 0, scheduled: 0 }
    }
    const total = orgData.stats.total || orgData.totalJobs || 0
    const sent = orgData.stats.dispatched || orgData.sentCount || 0
    const failed = (orgData.stats.failed || 0) + (orgData.stats.blocked || 0) || orgData.failedCount || 0
    const pending = (orgData.stats.proposed || 0) + (orgData.stats.approved || 0) || orgData.pendingCount || 0
    const scheduled = orgData.stats.scheduled || orgData.scheduledCount || 0

    return { total, sent, failed, pending, scheduled }
  }, [orgData])

  // Channel breakdown for selected organization
  const orgTotalSent = (orgData?.channelBreakdown || []).reduce((sum, c) => sum + c.sent, 0)
  const orgEmailSent = orgData?.channelBreakdown.find((c) => c.channel === 'Email')?.sent || 0
  const orgWaSent = orgData?.channelBreakdown.find((c) => c.channel === 'WhatsApp')?.sent || 0
  const orgSmsSent = orgData?.channelBreakdown.find((c) => c.channel === 'SMS')?.sent || 0

  const orgEmailPct = orgTotalSent > 0 ? Math.round((orgEmailSent / orgTotalSent) * 100) : 50
  const orgWaPct = orgTotalSent > 0 ? Math.round((orgWaSent / orgTotalSent) * 100) : 50
  const orgSmsPct = orgTotalSent > 0 ? Math.max(0, 100 - orgEmailPct - orgWaPct) : 0

  return (
    <div className="admin-page-container">
      {/* ── Page Header ── */}
      <div className="admin-page-header">
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
            {selectedOrgId && (
              <AdminButton
                variant="outline"
                size="sm"
                icon={<ArrowLeft size={14} />}
                onClick={handleBackToOrgs}
                tooltip="Return to all organizations"
                style={{ marginRight: '0.25rem' }}
              >
                Back to Organizations
              </AdminButton>
            )}
            <h2 className="admin-page-heading">
              {selectedOrgId
                ? `${currentSelectedOrg?.organizationName || 'Organization'} Reminders`
                : 'Payment Reminders Operations'}
            </h2>
          </div>
          <p className="admin-page-subheading">
            {selectedOrgId
              ? `Dedicated reminder delivery telemetry, scheduled sequences, and message history for ${currentSelectedOrg?.organizationName || 'this organization'}.`
              : 'Select an organization to inspect its dedicated payment reminder queues, delivery gateways, and dispatch history.'}
          </p>
        </div>

        <div className="admin-page-actions" style={{ display: 'flex', gap: '0.65rem', alignItems: 'center' }}>
          <div className="admin-data-source-pill" title="Live Database Telemetry">
            <span className="source-dot live" />
            <span>Live DB Telemetry</span>
          </div>
          <AdminButton
            variant="outline"
            size="sm"
            icon={<RefreshCw size={13} className={isRefreshing ? 'spin' : ''} />}
            onClick={handleRefresh}
            loading={isRefreshing}
            tooltip="Refresh live reminder metrics"
          >
            Refresh
          </AdminButton>

          {selectedOrgId && currentSelectedOrg ? (
            <AdminButton
              variant={currentSelectedOrg.status === 'active' ? 'danger' : 'primary'}
              size="sm"
              icon={currentSelectedOrg.status === 'active' ? <Pause size={14} /> : <Play size={14} />}
              onClick={() =>
                setTargetOrgToggle({
                  id: currentSelectedOrg.organizationId,
                  name: currentSelectedOrg.organizationName,
                  current: currentSelectedOrg.status,
                })
              }
              tooltip={
                currentSelectedOrg.status === 'active'
                  ? 'Pause reminders for this organization'
                  : 'Resume reminders for this organization'
              }
            >
              {currentSelectedOrg.status === 'active' ? 'Pause Tenant Reminders' : 'Resume Tenant Reminders'}
            </AdminButton>
          ) : (
            <AdminButton
              variant={globalData.automaticRemindersActive ? 'danger' : 'primary'}
              size="sm"
              icon={globalData.automaticRemindersActive ? <Pause size={14} /> : <Play size={14} />}
              onClick={() => setToggleAutoModal(true)}
              tooltip="Global pause switch for all scheduled cron reminder dispatch jobs"
            >
              {globalData.automaticRemindersActive ? 'Pause Automatic Reminders' : 'Resume Automatic Reminders'}
            </AdminButton>
          )}
        </div>
      </div>

      {/* Notifications / Alerts */}
      {toastMsg && (
        <div className="admin-alert admin-alert-info">
          <CheckCircle2 size={16} className="text-success" />
          <span>{toastMsg}</span>
        </div>
      )}

      {error && (
        <div className="admin-alert admin-alert-danger">
          <AlertTriangle size={16} />
          <span>{error}</span>
        </div>
      )}

      {/* ========================================================================= */}
      {/* STEP 1: ORGANIZATION LIST VIEW (When no organization is selected)        */}
      {/* ========================================================================= */}
      {!selectedOrgId && (
        <>
          {/* Top KPI Cards — Global Platform Overview */}
          <div className="admin-stat-cards-grid">
            <AdminStatCard
              label="Registered Organizations"
              value={globalData.orgActivity.length}
              icon={<Building2 size={20} />}
              description="Tenants with reminder policies"
            />
            <AdminStatCard
              label="Total Reminder Jobs"
              value={globalData.totalJobs.toLocaleString()}
              icon={<BellRing size={20} />}
              description="Created across all tenants"
            />
            <AdminStatCard
              label="Delivered Successfully"
              value={globalData.sentCount.toLocaleString()}
              changeType={globalData.sentCount > 0 ? 'positive' : 'neutral'}
              change={globalData.totalJobs > 0 ? `${Math.round((globalData.sentCount / globalData.totalJobs) * 100)}%` : '0%'}
              icon={<CheckCircle2 size={20} className="text-success" />}
              description="Delivery confirmation receipts"
            />
            <AdminStatCard
              label="Delivery Exceptions"
              value={(globalData.failedCount + globalData.blockedCount).toLocaleString()}
              changeType={globalData.failedCount > 0 ? 'negative' : 'positive'}
              icon={<AlertTriangle size={20} className={globalData.failedCount > 0 ? 'text-danger' : 'text-muted'} />}
              description="Failed or blocked dispatches"
            />
          </div>

          {/* Organizations Table Card */}
          <div className="admin-card admin-table-card">
            <div className="admin-card-header" style={{ padding: '1.25rem 1.5rem 0.75rem 1.5rem', flexWrap: 'wrap', gap: '1rem' }}>
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
                  <h3 className="admin-card-title">Select an Organization</h3>
                  <span className="org-live-tag">Real-Time Database Feed</span>
                </div>
                <p className="admin-card-subtitle">
                  Click any organization row to inspect its dedicated reminder tracking, message history, and failure diagnostics.
                </p>
              </div>

              {/* Organization Search Filter */}
              <div className="admin-search-box" style={{ minWidth: '260px' }}>
                <Search size={14} className="search-icon" />
                <input
                  type="text"
                  placeholder="Search organization by name or ID..."
                  value={orgSearch}
                  onChange={(e) => setOrgSearch(e.target.value)}
                  className="admin-search-input"
                />
              </div>
            </div>

            <div className="admin-table-container">
              <table className="admin-table">
                <thead>
                  <tr>
                    <th>Organization</th>
                    <th>Active Schedules</th>
                    <th>Total Reminders</th>
                    <th>Sent / Dispatched</th>
                    <th>Pending</th>
                    <th>Failures</th>
                    <th>Status</th>
                    <th style={{ textAlign: 'right' }}>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {globalLoading ? (
                    <tr>
                      <td colSpan={8} className="admin-table-empty">
                        <RefreshCw size={24} className="spin" style={{ margin: '0 auto 0.5rem' }} />
                        <div className="empty-title">Loading organizations from database...</div>
                      </td>
                    </tr>
                  ) : filteredOrganizations.length === 0 ? (
                    <tr>
                      <td colSpan={8} className="admin-table-empty">
                        <Building2 size={32} className="empty-icon" />
                        <div className="empty-title">No organizations found</div>
                        <div className="empty-desc">
                          {orgSearch ? 'No organizations match your search query.' : 'No registered organizations found in the database.'}
                        </div>
                      </td>
                    </tr>
                  ) : (
                    filteredOrganizations.map((org) => (
                      <tr
                        key={org.organizationId}
                        className="admin-table-clickable-row"
                        onClick={() => handleSelectOrg(org.organizationId)}
                        style={{ cursor: 'pointer' }}
                      >
                        <td>
                          <div className="admin-org-name-cell">
                            <span className="admin-org-avatar">{org.organizationName.slice(0, 2).toUpperCase()}</span>
                            <div>
                              <span className="font-semibold" style={{ display: 'block' }}>{org.organizationName}</span>
                              <span className="text-muted text-xs font-mono">{org.organizationId.slice(0, 8)}...</span>
                            </div>
                          </div>
                        </td>
                        <td>
                          <span className="admin-data-pill font-mono">
                            {org.activeSchedules} / {org.totalSchedules} active
                          </span>
                        </td>
                        <td>
                          <strong>{org.totalJobs}</strong>
                        </td>
                        <td>
                          <span className="text-success font-semibold">{org.dispatchedThisMonth}</span>
                        </td>
                        <td>
                          <span className="text-warning font-semibold">{org.pendingJobs}</span>
                        </td>
                        <td>
                          {org.failedJobs > 0 ? (
                            <span className="text-danger font-semibold">{org.failedJobs}</span>
                          ) : (
                            <span className="text-muted">0</span>
                          )}
                        </td>
                        <td>
                          <StatusBadge
                            status={org.status === 'paused' ? 'suspended' : 'active'}
                            label={org.status === 'paused' ? 'Paused' : 'Active'}
                          />
                        </td>
                        <td style={{ textAlign: 'right' }} onClick={(e) => e.stopPropagation()}>
                          <div style={{ display: 'inline-flex', gap: '0.4rem', alignItems: 'center' }}>
                            <AdminButton
                              variant="primary"
                              size="sm"
                              icon={<ArrowRight size={13} />}
                              iconPosition="right"
                              onClick={() => handleSelectOrg(org.organizationId)}
                              tooltip="View dedicated reminder tracking"
                            >
                              View Reminders
                            </AdminButton>
                          </div>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}

      {/* ========================================================================= */}
      {/* STEP 2: DEDICATED ORGANIZATION REMINDER VIEW (When an org is selected)   */}
      {/* ========================================================================= */}
      {selectedOrgId && (
        <>
          {/* Top Banner Navigation Pill */}
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              background: '#ffffff',
              border: '1px solid #e2e8f0',
              borderRadius: '8px',
              padding: '0.85rem 1.25rem',
              marginBottom: '1.25rem',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
              <div
                style={{
                  width: '36px',
                  height: '36px',
                  borderRadius: '8px',
                  background: '#059669',
                  color: '#ffffff',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontWeight: 700,
                  fontSize: '0.9rem',
                }}
              >
                {(currentSelectedOrg?.organizationName || 'ORG').slice(0, 2).toUpperCase()}
              </div>
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                  <h3 style={{ margin: 0, fontSize: '1rem', fontWeight: 700, color: '#0f172a' }}>
                    {currentSelectedOrg?.organizationName || 'Organization'}
                  </h3>
                  <StatusBadge
                    status={currentSelectedOrg?.status === 'paused' ? 'suspended' : 'active'}
                    label={currentSelectedOrg?.status === 'paused' ? 'Paused' : 'Active'}
                  />
                  <span className="admin-data-pill font-mono text-xs">{selectedOrgId}</span>
                </div>
                <div className="text-muted text-xs" style={{ marginTop: '0.15rem' }}>
                  Showing ONLY reminder records belonging to this organization.
                </div>
              </div>
            </div>

            <AdminButton
              variant="outline"
              size="sm"
              icon={<ArrowLeft size={13} />}
              onClick={handleBackToOrgs}
            >
              Back to Organizations
            </AdminButton>
          </div>

          {/* Requirement 3: 5 Stat Cards (Total, Sent, Failed, Pending, Scheduled) */}
          <div className="admin-stat-cards-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))' }}>
            <AdminStatCard
              label="Total Reminders"
              value={orgStats.total.toLocaleString()}
              icon={<BellRing size={20} />}
              description="Sequences for this organization"
            />
            <AdminStatCard
              label="Sent Reminders"
              value={orgStats.sent.toLocaleString()}
              changeType={orgStats.sent > 0 ? 'positive' : 'neutral'}
              change={orgStats.total > 0 ? `${Math.round((orgStats.sent / orgStats.total) * 100)}%` : '0%'}
              icon={<CheckCircle2 size={20} className="text-success" />}
              description="Confirmed delivered receipts"
            />
            <AdminStatCard
              label="Failed Reminders"
              value={orgStats.failed.toLocaleString()}
              changeType={orgStats.failed > 0 ? 'negative' : 'positive'}
              icon={<AlertTriangle size={20} className={orgStats.failed > 0 ? 'text-danger' : 'text-muted'} />}
              description="Delivery errors or bounces"
            />
            <AdminStatCard
              label="Pending Reminders"
              value={orgStats.pending.toLocaleString()}
              changeType={orgStats.pending > 0 ? 'neutral' : 'positive'}
              icon={<Clock size={20} className="text-warning" />}
              description="Awaiting review or approval"
            />
            <AdminStatCard
              label="Scheduled Reminders"
              value={orgStats.scheduled.toLocaleString()}
              changeType="neutral"
              icon={<Calendar size={20} className="text-info" />}
              description="Queued for automated dispatch"
            />
          </div>

          {/* Delivery Channels Breakdown for Selected Organization */}
          <div className="admin-dashboard-content-grid" style={{ marginBottom: '1.5rem' }}>
            {/* Channel Breakdown */}
            <section className="admin-card">
              <div className="admin-card-header">
                <div>
                  <h3 className="admin-card-title">Delivery Channels Telemetry</h3>
                  <p className="admin-card-subtitle">Dispatch volume for {currentSelectedOrg?.organizationName || 'this tenant'}</p>
                </div>
                <span className="admin-data-pill">Live Gateways</span>
              </div>

              <div className="admin-sub-metrics-row">
                {(orgData?.channelBreakdown || []).map((c) => {
                  let iconNode = <MessageSquare size={16} />
                  if (c.channel === 'Email') iconNode = <Mail size={16} />
                  if (c.channel === 'SMS') iconNode = <Smartphone size={16} />

                  return (
                    <div key={c.channel} className="admin-sub-stat-box active">
                      <div className="stat-box-label" style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                        {iconNode} {c.channel}
                      </div>
                      <div className="stat-box-number">{c.sent.toLocaleString()}</div>
                      <div className="stat-box-pct text-muted">{c.failed} failures</div>
                    </div>
                  )
                })}
              </div>

              <div className="admin-sub-bar-container">
                <div className="admin-sub-bar-labels">
                  <span>Channel Delivery Balance</span>
                  <span>{orgTotalSent > 0 ? `Email (${orgEmailPct}%) • WhatsApp (${orgWaPct}%)` : 'Active Gateway Telemetry'}</span>
                </div>
                <div className="admin-stacked-bar">
                  <div className="bar-segment active" style={{ width: `${orgEmailPct}%` }} title={`Email: ${orgEmailPct}%`} />
                  <div className="bar-segment trial" style={{ width: `${orgWaPct}%` }} title={`WhatsApp: ${orgWaPct}%`} />
                  <div className="bar-segment past-due" style={{ width: `${orgSmsPct}%` }} title={`SMS: ${orgSmsPct}%`} />
                </div>
              </div>
            </section>

            {/* Organization Operating Policy */}
            <section className="admin-card">
              <div className="admin-card-header">
                <div>
                  <h3 className="admin-card-title">Tenant Automation Status</h3>
                  <p className="admin-card-subtitle">Scheduler and cadence parameters</p>
                </div>
                <span className={`admin-badge ${currentSelectedOrg?.status === 'active' ? 'admin-badge-active' : 'admin-badge-suspended'}`}>
                  {currentSelectedOrg?.status === 'active' ? 'Automation Active' : 'Automation Paused'}
                </span>
              </div>

              <div className="admin-info-definition-list">
                <div className="admin-info-item">
                  <span className="info-label">Active Reminder Schedules</span>
                  <span className="info-value font-semibold">
                    {currentSelectedOrg?.activeSchedules || 0} active sequence(s)
                  </span>
                </div>
                <div className="admin-info-item">
                  <span className="info-label">Delivery Success Rate</span>
                  <span className="info-value font-semibold text-success">
                    {currentSelectedOrg?.successRate ?? 100}%
                  </span>
                </div>
                <div className="admin-info-item">
                  <span className="info-label">Primary Gateway Delivery</span>
                  <span className="info-value text-success font-semibold">Email SMTP & WhatsApp Cloud API</span>
                </div>
                <div className="admin-info-item">
                  <span className="info-label">Lifecycle Retries</span>
                  <span className="info-value">3 attempts over 72 hours</span>
                </div>
              </div>
            </section>
          </div>

          {/* Requirement 4: Reminder History Table with All Specific Fields */}
          <div className="admin-card admin-table-card">
            <div className="admin-card-header" style={{ padding: '1.25rem 1.5rem 0.75rem 1.5rem', flexWrap: 'wrap', gap: '1rem' }}>
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
                  <h3 className="admin-card-title">
                    Reminder History — {currentSelectedOrg?.organizationName || 'Organization'}
                  </h3>
                  <span className="org-live-tag">Tenant Database Records</span>
                </div>
                <p className="admin-card-subtitle">
                  Invoice reference, recipient, channel, scheduled date, dispatch timestamp, and failure diagnostics.
                </p>
              </div>

              {/* Search & Status Filter */}
              <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
                <div className="admin-search-box" style={{ minWidth: '220px' }}>
                  <Search size={14} className="search-icon" />
                  <input
                    type="text"
                    placeholder="Search recipient or invoice..."
                    value={jobSearch}
                    onChange={(e) => {
                      setJobSearch(e.target.value)
                      setCurrentPage(1)
                    }}
                    className="admin-search-input"
                  />
                </div>
                <select
                  value={jobStatusFilter}
                  onChange={(e) => {
                    setJobStatusFilter(e.target.value)
                    setCurrentPage(1)
                  }}
                  className="admin-form-input"
                  style={{ fontSize: '0.82rem', padding: '0.35rem 0.6rem', height: '36px' }}
                >
                  <option value="all">All Statuses ({activeOrgJobs.length})</option>
                  <option value="dispatched">Sent / Dispatched</option>
                  <option value="scheduled">Scheduled</option>
                  <option value="proposed">Awaiting Approval</option>
                  <option value="approved">Approved</option>
                  <option value="failed">Failed</option>
                  <option value="blocked">Blocked</option>
                  <option value="rejected">Rejected</option>
                </select>
              </div>
            </div>

            <div className="admin-table-container">
              <table className="admin-table">
                <thead>
                  <tr>
                    <th>Invoice Reference</th>
                    <th>Recipient</th>
                    <th>Channel & Tone</th>
                    <th>Status</th>
                    <th>Scheduled Date</th>
                    <th>Sent Date</th>
                    <th>Failure Reason</th>
                  </tr>
                </thead>
                <tbody>
                  {orgLoading ? (
                    <tr>
                      <td colSpan={7} className="admin-table-empty">
                        <RefreshCw size={24} className="spin" style={{ margin: '0 auto 0.5rem' }} />
                        <div className="empty-title">Loading reminder history for this organization...</div>
                      </td>
                    </tr>
                  ) : paginatedJobs.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="admin-table-empty">
                        <BellRing size={32} className="empty-icon" />
                        <div className="empty-title">No reminder records found for this organization</div>
                        <div className="empty-desc">
                          {jobSearch || jobStatusFilter !== 'all'
                            ? 'No reminder records match your filter criteria.'
                            : 'This organization has not dispatched or scheduled any reminders yet.'}
                        </div>
                      </td>
                    </tr>
                  ) : (
                    paginatedJobs.map((job) => {
                      const isFailed = job.status === 'failed' || job.status === 'blocked'
                      const isDispatched = job.status === 'dispatched'

                      return (
                        <tr key={job.id}>
                          {/* Invoice Reference */}
                          <td>
                            <div className="font-semibold" style={{ color: '#0f172a', display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                              <FileText size={13} className="text-muted" />
                              <span>Invoice #{job.invoiceNumber || '—'}</span>
                            </div>
                            <div className="text-muted text-xs font-mono" style={{ marginTop: '0.1rem' }}>
                              Job: {job.id.slice(0, 8)}...
                            </div>
                          </td>

                          {/* Recipient */}
                          <td>
                            <div className="font-semibold" style={{ color: '#0f172a' }}>
                              {job.customerName || 'Customer'}
                            </div>
                            <div className="text-muted text-xs">
                              {job.customerEmail || job.recipient || job.customerPhone || '—'}
                            </div>
                          </td>

                          {/* Channel & Tone */}
                          <td>
                            <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                              <span className="admin-data-pill" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.25rem' }}>
                                {job.channel.toLowerCase() === 'email' ? (
                                  <Mail size={12} />
                                ) : (
                                  <MessageSquare size={12} />
                                )}
                                {job.channel}
                              </span>
                              {job.tone && (
                                <span className="text-muted text-xs font-medium">
                                  {job.tone}
                                </span>
                              )}
                            </div>
                          </td>

                          {/* Status */}
                          <td>
                            <StatusBadge
                              status={
                                isDispatched
                                  ? 'active'
                                  : job.status === 'approved' || job.status === 'scheduled'
                                  ? 'trial'
                                  : isFailed
                                  ? 'suspended'
                                  : 'trial'
                              }
                              label={
                                job.status === 'proposed'
                                  ? 'Awaiting Approval'
                                  : job.status.charAt(0).toUpperCase() + job.status.slice(1)
                              }
                            />
                          </td>

                          {/* Scheduled Date */}
                          <td className="text-muted text-sm font-mono">
                            {job.scheduledDate || '—'}
                          </td>

                          {/* Sent Date */}
                          <td className="text-muted text-sm">
                            {job.sentDate || job.dispatchedAt ? (
                              <span style={{ color: '#059669', fontWeight: 500 }}>
                                {new Date(job.sentDate || job.dispatchedAt!).toLocaleString('en-IN', {
                                  day: '2-digit',
                                  month: 'short',
                                  hour: '2-digit',
                                  minute: '2-digit',
                                })}
                              </span>
                            ) : (
                              <span className="text-muted">— Not Sent</span>
                            )}
                          </td>

                          {/* Failure Reason */}
                          <td>
                            {isFailed ? (
                              <div
                                style={{
                                  background: '#fef2f2',
                                  border: '1px solid #fecaca',
                                  padding: '0.25rem 0.5rem',
                                  borderRadius: '4px',
                                  color: '#991b1b',
                                  fontSize: '0.75rem',
                                  fontFamily: 'monospace',
                                  display: 'inline-flex',
                                  alignItems: 'center',
                                  gap: '0.35rem',
                                  maxWidth: '240px',
                                }}
                                title={job.failureReason || 'Failed to dispatch'}
                              >
                                <AlertCircle size={12} className="flex-shrink-0" />
                                <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                                  {job.failureReason || 'Delivery failure'}
                                </span>
                              </div>
                            ) : (
                              <span className="text-muted text-xs">—</span>
                            )}
                          </td>
                        </tr>
                      )
                    })
                  )}
                </tbody>
              </table>
            </div>

            {/* Pagination Footer */}
            {filteredJobs.length > pageSize && (
              <div className="admin-pagination-footer" style={{ borderTop: '1px solid #e2e8f0', padding: '0.75rem 1.25rem' }}>
                <div className="pagination-info">
                  Showing <strong>{Math.min((currentPage - 1) * pageSize + 1, filteredJobs.length)}</strong> to{' '}
                  <strong>{Math.min(currentPage * pageSize, filteredJobs.length)}</strong> of <strong>{filteredJobs.length}</strong> jobs
                </div>
                <div className="pagination-controls">
                  <AdminButton
                    variant="outline"
                    size="sm"
                    icon={<ChevronLeft size={14} />}
                    disabled={currentPage === 1}
                    onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                  >
                    Previous
                  </AdminButton>
                  <AdminButton
                    variant="outline"
                    size="sm"
                    icon={<ChevronRight size={14} />}
                    iconPosition="right"
                    disabled={currentPage === totalPages}
                    onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
                  >
                    Next
                  </AdminButton>
                </div>
              </div>
            )}
          </div>
        </>
      )}

      {/* ── Global Pause Confirmation Dialog ── */}
      {toggleAutoModal && (
        <AdminConfirmDialog
          isOpen={true}
          onClose={() => setToggleAutoModal(false)}
          title={globalData.automaticRemindersActive ? 'Pause Automatic Reminders Globally?' : 'Resume Automatic Reminders?'}
          description={
            globalData.automaticRemindersActive
              ? 'This will immediately halt all scheduled automated reminder cron dispatch jobs across all organizations. Manual dispatching will remain available.'
              : 'This will resume automated reminder dispatching according to active organization schedules.'
          }
          confirmLabel={globalData.automaticRemindersActive ? 'Pause Reminders' : 'Resume Reminders'}
          isDanger={globalData.automaticRemindersActive}
          onConfirm={handleToggleAuto}
          requireReason={true}
          loading={isTogglingAuto}
        />
      )}

      {/* ── Organization Pause Confirmation Dialog ── */}
      {targetOrgToggle && (
        <AdminConfirmDialog
          isOpen={true}
          onClose={() => setTargetOrgToggle(null)}
          title={
            targetOrgToggle.current === 'active'
              ? `Pause Reminders for ${targetOrgToggle.name}?`
              : `Resume Reminders for ${targetOrgToggle.name}?`
          }
          description={
            targetOrgToggle.current === 'active'
              ? `This will disable automated reminder schedules for ${targetOrgToggle.name}. Outstanding invoices will not trigger reminders until resumed.`
              : `This will reactivate reminder schedules for ${targetOrgToggle.name}.`
          }
          confirmLabel={targetOrgToggle.current === 'active' ? 'Pause Reminders' : 'Resume Reminders'}
          isDanger={targetOrgToggle.current === 'active'}
          onConfirm={handleToggleOrgReminders}
          requireReason={true}
          loading={isTogglingOrg}
        />
      )}
    </div>
  )
}
