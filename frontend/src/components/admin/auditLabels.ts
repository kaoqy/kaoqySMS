const actionLabels: Record<string, string> = {
  account_register: '启动注册任务',
  account_create_manual: '手动添加账号',
  account_password_view: '查看账号密码',
  account_sync_numbers: '同步账号号码',
  account_relogin: '重新登录账号',
  account_patch: '修改账号',
  account_delete: '删除账号',
  admin_login_failed: '管理员登录失败',
  admin_login: '管理员登录',
  admin_change_password: '修改管理员密码',
  number_patch: '修改号码',
  number_release: '释放号码',
  number_renew: '生成续费订单',
  sms_poll: '手动抓取短信',
  order_create: '创建订单',
  order_paid: '确认订单支付',
  order_cancel: '取消订单',
  settings_update: '保存设置',
  job_run: '运行调度任务',
  setup_complete: '完成初始化',
}

export function auditActionLabel(action: string): string {
  return Object.prototype.hasOwnProperty.call(actionLabels, action) ? actionLabels[action] : action
}
