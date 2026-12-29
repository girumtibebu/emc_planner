import { call } from 'frappe-ui'

const PREFIX = 'emc_planner.commercial.api.'

const json = (value) => (value == null ? undefined : JSON.stringify(value))

export const api = {
  getWorkspace: (plan, versions) =>
    call(PREFIX + 'planning.get_workspace', { plan, versions: json(versions) }),

  applyOps: (version, ops, expectedModified, versions) =>
    call(PREFIX + 'planning.apply_ops', {
      version,
      ops: JSON.stringify(ops),
      expected_modified: expectedModified,
      versions: json(versions),
    }),

  createVersion: (args, versions) =>
    call(PREFIX + 'version.create', { ...args, versions: json(versions) }),
  getPanel: (doctype, name) => call(PREFIX + 'panels.get_panel', { doctype, name }),
  savePanel: (doctype, name, values, modified) => call(PREFIX + 'panels.save_panel', { doctype, name, values: JSON.stringify(values), modified }),
  runPanelAction: (doctype, name, action) => call(PREFIX + 'panels.run_action', { doctype, name, action }),
  submitRevision: (version, versions) => call(PREFIX + 'version.submit_revision', { version, versions: json(versions) }),
  deleteBlock: (version) => call(PREFIX + 'version.delete_block', { version }),
  deleteVersion: (version, versions) => call(PREFIX + 'version.delete', { version, versions: json(versions) }),
  approveRevision: (version, versions) => call(PREFIX + 'version.approve_revision', { version, versions: json(versions) }),
  rejectRevision: (version, reason, versions) => call(PREFIX + 'version.reject_revision', { version, reason, versions: json(versions) }),
  billToClient: (version, rows, versions) => call(PREFIX + 'version.bill_to_client', { version, rows: JSON.stringify(rows), versions: json(versions) }),
  saveColumns: (choice) => call(PREFIX + 'planning.save_columns', { choice: JSON.stringify(choice) }),
  setItemField: (version, rowKey, field, value, versions) =>
    call(PREFIX + 'planning.set_item_field', { version, row_key: rowKey, field, value, versions: json(versions) }),


  logView: (plan) => call(PREFIX + 'activity.log_view', { plan }),
  getActivity: (plan, version) => call(PREFIX + 'activity.get_activity', { plan, version: version || undefined }),
  me: () => call(PREFIX + 'activity.me'),
  getComments: (plan) => call(PREFIX + 'activity.get_comments', { plan }),
  addComment: (plan, content) => call(PREFIX + 'activity.add_comment', { plan, content }),
  deleteComment: (plan, comment) => call(PREFIX + 'activity.delete_comment', { plan, comment }),

  getDetails: (plan) => call(PREFIX + 'details.get_details', { plan }),
  changeLink: (plan, doctype, name) => call(PREFIX + 'linking.change_link', { plan, doctype, name }),
  assign: (plan, user) => call(PREFIX + 'details.assign', { plan, user }),
  unassign: (plan, user) => call(PREFIX + 'details.unassign', { plan, user }),
  users: () => call(PREFIX + 'details.users'),
  setOwner: (plan, user) => call(PREFIX + 'details.set_owner', { plan, user }),
  removeAttachment: (plan, file) => call(PREFIX + 'details.remove_attachment', { plan, file }),

  upload: (plan, file) => api.uploadTo('Commercial Planner', plan, file),

  async uploadTo(doctype, docname, file) {
    const form = new FormData()
    form.append('file', file, file.name)
    form.append('is_private', '1')
    form.append('doctype', doctype)
    form.append('docname', docname)
    form.append('folder', 'Home/Attachments')
    const response = await fetch('/api/method/upload_file', {
      method: 'POST',
      body: form,
      credentials: 'include',
      headers: { 'X-Frappe-CSRF-Token': window.csrf_token },
    })
    if (!response.ok) throw new Error(`Upload failed (${response.status})`)
    return (await response.json()).message
  },

  getSourcing: (version) => call(PREFIX + 'sourcing.get_sourcing', { version }),
  getSyncStatus: (plan) => call(PREFIX + 'planning.sync_status', { plan }),
  syncQuotation: (version, versions) => call(PREFIX + 'planning.sync_quotation', { version, versions: json(versions) }),
  refreshActuals: (plan) => call(PREFIX + 'actuals.refresh', { plan }),
  pushBudget: (version, versions) => call(PREFIX + 'budget.push', { version, versions: json(versions) }),
  costTemplates: () => call(PREFIX + 'planning.cost_templates'),
  getFinance: (plan) => call(PREFIX + 'finance.get_finance', { plan }),
  draftSalesInvoice: (plan, salesOrder) => call(PREFIX + 'finance.draft_sales_invoice', { plan, sales_order: salesOrder }),
  draftPurchaseInvoice: (plan, purchaseOrder) => call(PREFIX + 'finance.draft_purchase_invoice', { plan, purchase_order: purchaseOrder }),
  draftAdvance: (plan, purchaseOrder) => call(PREFIX + 'finance.draft_advance', { plan, purchase_order: purchaseOrder }),
  approveInvoice: (plan, invoice) => call(PREFIX + 'finance.approve_invoice', { plan, invoice }),
  approvePurchaseOrder: (plan, purchaseOrder) => call(PREFIX + 'finance.approve_purchase_order', { plan, purchase_order: purchaseOrder }),
  approvePayment: (plan, entry) => call(PREFIX + 'finance.approve_payment', { plan, entry }),
  registerPayment: (plan, invoice, amount, reference, postingDate) =>
    call(PREFIX + 'finance.register_payment', { plan, invoice, amount, reference, posting_date: postingDate }),
  requestPayment: (plan, term) => call(PREFIX + 'finance.request_payment', { plan, term }),
  registerAdvance: (plan, salesOrder, amount, reference, postingDate) =>
    call(PREFIX + 'finance.register_advance', { plan, sales_order: salesOrder, amount, reference, posting_date: postingDate }),
  recordExpense: (version, rowKey, amount, description, postingDate) =>
    call(PREFIX + 'finance.record_expense', { version, row_key: rowKey, amount, description, posting_date: postingDate }),
  addToSalesOrder: (version, rows, versions) => call(PREFIX + 'version.add_to_sales_order', { version, rows: json(rows), versions: json(versions) }),
  getDocuments: (plan) => call(PREFIX + 'planning.get_documents', { plan }),
  newQuotation: (plan) => call(PREFIX + 'planning.new_quotation', { plan }),
  listSuppliers: () =>
    call('frappe.client.get_list', {
      doctype: 'Supplier',
      fields: ['name', 'supplier_name', 'supplier_group'],
      filters: { disabled: 0 },
      order_by: 'name asc',
      limit_page_length: 500,
    }),
  addRequested: (version, items, parentKey) => call(PREFIX + 'sourcing.add_requested', { version, items: JSON.stringify(items), parent_key: parentKey }),
  sendRfq: (version, rows, suppliers, message) =>
    call(PREFIX + 'sourcing.send_rfq', { version, rows: JSON.stringify(rows), suppliers: JSON.stringify(suppliers), message }),
  bidForm: (version, rfq, supplier, revise) => call(PREFIX + 'sourcing.bid_form', { version, rfq, supplier, revise: revise || null }),
  enterBid: (version, rfq, supplier, rates, validTill, submit, revise) =>
    call(PREFIX + 'sourcing.enter_bid', {
      version, rfq, supplier, rates: JSON.stringify(rates), valid_till: validTill || null, submit: submit ? 1 : 0, revise: revise || null,
    }),
  pullQuotes: (version) => call(PREFIX + 'sourcing.pull_quotes', { version }),
  selectQuote: (version, rowKey, supplierQuotation) =>
    call(PREFIX + 'sourcing.select_quote', { version, row_key: rowKey, supplier_quotation: supplierQuotation }),
  createPurchaseOrders: (version, submit, supplier) =>
    call(PREFIX + 'sourcing.create_purchase_orders', { version, submit: submit ? 1 : 0, supplier: supplier || null }),
  settleInternal: (version) => call(PREFIX + 'sourcing.settle_internal', { version }),

  getItemName: (item) =>
    call('frappe.client.get_value', { doctype: 'Item', fieldname: 'item_name', filters: item }).then((r) => r?.item_name),

  searchLink: (doctype, txt) =>
    call('frappe.desk.search.search_link', { doctype, txt: txt || '', page_length: 10 }),
}

export const deskUrl = (doctype, name) =>
  `/desk/${doctype.toLowerCase().replace(/ /g, '-')}/${encodeURIComponent(name)}`
