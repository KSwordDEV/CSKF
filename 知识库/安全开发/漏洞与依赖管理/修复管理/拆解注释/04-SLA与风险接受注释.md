# 注释 04：SLA 配置与计算、风险接受到期恢复与重导入重激活

本注释逐段说明 DefectDojo 3.6.100 的 SLA 配置模型与变更重算、系统设置中的 SLA/风险接受默认值、Finding 的 SLA 起止日期与违约判定、风险接受（Full/Simple）模型与到期/恢复/删除/成员释放、风险接受 API 校验与动作，以及重导入重新激活 Finding 时 SLA 重启和重复件状态处理。

固定上游：

- `DefectDojo/django-DefectDojo`，标签 `3.6.100`，提交 `9a5e0793c1e15dd7c63803842abbdbe8ab035c76`，许可 BSD-3-Clause，取得日期 2026-12-21。

原文件（路径相对仓库根，原文在 [`../上游原文/django-DefectDojo-3.6.100/`](../上游原文/django-DefectDojo-3.6.100/LICENSE.md) 下同名位置）：

- `dojo/models.py`
- `dojo/system_settings/models.py`
- `dojo/finding/models.py`
- `dojo/sla_config/helpers.py`
- `dojo/sla_config/views.py`
- `dojo/risk_acceptance/models.py`
- `dojo/risk_acceptance/helper.py`
- `dojo/risk_acceptance/api/serializer.py`
- `dojo/risk_acceptance/api/mixins.py`
- `dojo/risk_acceptance/api/views.py`
- `dojo/importers/default_reimporter.py`

对应主文章节：第 8、9、11 节（SLA、风险接受、版本与文档差异）。

说明：代码块为上游原文节选，未改动代码字符；中文说明写在代码块后的条目里，少量以 `#` 引导的行是原文注释而非本库补写。行号均指固定提交中的原文件行号，不是本文件的页内行号。所有判断来自静态阅读与同提交官方文档，未安装、启动或执行 DefectDojo、Django、PostgreSQL、Redis、Celery，未执行任何管理命令、导入器或检测规则。

---

本注释静态阅读 DefectDojo 3.6.100 的 SLA 配置、Finding 的 SLA 到期计算、SLA 配置变更后的异步重算任务，以及完整风险接受（Full Risk Acceptance）的模型、到期/恢复/删除/释放、Simple Risk Acceptance、相关 API 校验与动作，最后说明重导入重新激活 Finding 时 SLA 重启与重复件处理。

## 1. `SLA_Configuration` 模型与变更重算

原文件 `dojo/models.py` L264-322：

```python
SLA_DAYS_MAX = 36500


class SLA_Configuration(models.Model):
    name = models.CharField(max_length=128, unique=True, blank=False, verbose_name=_("Custom SLA Name"),
        help_text=_("A unique name for the set of SLAs."))
    description = models.CharField(
        max_length=512,
        null=True,
        blank=True)
    critical = models.IntegerField(
        default=7,
        validators=[MinValueValidator(0), MaxValueValidator(SLA_DAYS_MAX)],
        verbose_name=_("Critical Finding SLA Days"),
        help_text=_("The number of days to remediate a critical finding."))
    enforce_critical = models.BooleanField(
        default=True,
        verbose_name=_("Enforce Critical Finding SLA Days"),
        help_text=_("When enabled, critical findings will be assigned an SLA expiration date based on the critical finding SLA days within this SLA configuration."))
    high = models.IntegerField(
        default=30,
        validators=[MinValueValidator(0), MaxValueValidator(SLA_DAYS_MAX)],
        verbose_name=_("High Finding SLA Days"),
        help_text=_("The number of days to remediate a high finding."))
    enforce_high = models.BooleanField(
        default=True,
        verbose_name=_("Enforce High Finding SLA Days"),
        help_text=_("When enabled, high findings will be assigned an SLA expiration date based on the high finding SLA days within this SLA configuration."))
    medium = models.IntegerField(
        default=90,
        validators=[MinValueValidator(0), MaxValueValidator(SLA_DAYS_MAX)],
        verbose_name=_("Medium Finding SLA Days"),
        help_text=_("The number of days to remediate a medium finding."))
    enforce_medium = models.BooleanField(
        default=True,
        verbose_name=_("Enforce Medium Finding SLA Days"),
        help_text=_("When enabled, medium findings will be assigned an SLA expiration date based on the medium finding SLA days within this SLA configuration."))
    low = models.IntegerField(
        default=120,
        validators=[MinValueValidator(0), MaxValueValidator(SLA_DAYS_MAX)],
        verbose_name=_("Low Finding SLA Days"),
        help_text=_("The number of days to remediate a low finding."))
    enforce_low = models.BooleanField(
        default=True,
        verbose_name=_("Enforce Low Finding SLA Days"),
        help_text=_("When enabled, low findings will be assigned an SLA expiration date based on the low finding SLA days within this SLA configuration."))
    restart_sla_on_reactivation = models.BooleanField(
        default=False,
        verbose_name=_("Restart SLA when findings are reactivated"),
        help_text=_("When enabled, findings that were previously mitigated but are reactivated durign reimport will have their SLA period restarted."))
    async_updating = models.BooleanField(
        default=False,
        help_text=_("Findings under this SLA configuration are asynchronously being updated"))

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name
```

- L262-264 `SLA_DAYS_MAX = 36500`（约 100 年）；注释明确 0 表示 Finding 在 SLA 开始当天即到期。
- L267-316 字段：`name` 唯一；`description` 可空；`critical`/`high`/`medium`/`low` 默认值分别为 7/30/90/120 天，均使用 `MinValueValidator(0)` 与 `MaxValueValidator(SLA_DAYS_MAX)`；每个严重度各有一个 `enforce_<severity>` 布尔开关，默认全为 True，关闭后该严重度不计算到期日。
- OS 版本的 `SLA_Configuration` 只有 Critical/High/Medium/Low 四档，没有 Info 天数、没有按风险等级（Risk）配置的字段，也没有 SLA 类型字段；这一点与官方 SLA 文档中混入的 Pro 描述不同（见第 10 节）。
- L310-316 `restart_sla_on_reactivation` 默认 False，帮助文案说明重导入重新激活曾缓解的 Finding 时是否重启 SLA；`async_updating` 默认 False，帮助文案说明该配置下的 Finding 正在异步更新。L318-322 Meta 按 `name` 排序，`__str__` 返回配置名。


原文件 `dojo/models.py` L324-390：

```python
    def save(self, *args, **kwargs):
        # get the initial sla config before saving (if this is an existing sla config)
        initial_sla_config = None
        if self.pk is not None:
            initial_sla_config = SLA_Configuration.objects.get(pk=self.pk)
            # if initial config exists and async finding update is already running, revert sla config before saving
            if initial_sla_config and self.async_updating:
                self.critical = initial_sla_config.critical
                self.enforce_critical = initial_sla_config.enforce_critical
                self.high = initial_sla_config.high
                self.enforce_high = initial_sla_config.enforce_high
                self.medium = initial_sla_config.medium
                self.enforce_medium = initial_sla_config.enforce_medium
                self.low = initial_sla_config.low
                self.enforce_low = initial_sla_config.enforce_low

        super().save(*args, **kwargs)

        # if the initial sla config exists and async finding update is not running
        if initial_sla_config is not None and not self.async_updating:
            # check which sla days fields changed based on severity
            severities = []
            if (initial_sla_config.critical != self.critical) or (initial_sla_config.enforce_critical != self.enforce_critical):
                severities.append("Critical")
            if (initial_sla_config.high != self.high) or (initial_sla_config.enforce_high != self.enforce_high):
                severities.append("High")
            if (initial_sla_config.medium != self.medium) or (initial_sla_config.enforce_medium != self.enforce_medium):
                severities.append("Medium")
            if (initial_sla_config.low != self.low) or (initial_sla_config.enforce_low != self.enforce_low):
                severities.append("Low")
            # if severities have changed, update finding sla expiration dates with those severities
            if severities:
                # set the async updating flag to true for this sla config
                self.async_updating = True
                super().save(*args, **kwargs)
                # set the async updating flag to true for all products using this sla config
                products = Product.objects.filter(sla_configuration=self)
                for product in products:
                    product.async_updating = True
                    super(Product, product).save()
                # launch the async task to update all finding sla expiration dates
                from dojo.sla_config.helpers import async_update_sla_expiration_dates_sla_config_sync  # noqa: I001, PLC0415 circular import
                from dojo.celery_dispatch import dojo_dispatch_task  # noqa: PLC0415 circular import

                dojo_dispatch_task(
                    async_update_sla_expiration_dates_sla_config_sync,
                    self.id,
                    list(products.values_list("id", flat=True)),
                    severities=severities,
                )
                # The async task refetches and resets async_updating on its own copy.
                # Mirror that on this in-memory instance so a subsequent save() on the
                # same instance does not trigger the lock-revert path at line 1058.
                self.async_updating = False

    def delete(self, *args, **kwargs):
        logger.debug("%d sla configuration delete", self.id)

        if self.id != 1:
            super().delete(*args, **kwargs)
        else:
            msg = "Unable to delete default SLA Configuration"
            raise ValidationError(msg)

    def get_summary(self):
        return f"{self.name} - Critical: {self.critical}, High: {self.high}, Medium: {self.medium}, Low: {self.low}"

```

- L325-338 更新已有配置时先按 pk 读 `initial_sla_config`；若存在且当前实例 `self.async_updating` 为真，则把 `critical`、`enforce_critical`、`high`、`enforce_high`、`medium`、`enforce_medium`、`low`、`enforce_low` 全部回滚为旧值，再调用 `super().save()`——即异步重算进行中提交的 SLA 数值修改会被丢弃。
- L342-353 只有当旧配置存在且 `not self.async_updating` 时，才比较每个严重度的天数或 enforce 开关是否变化，把变化的严重度名加入 `severities`。
- L355-363 若有严重度变化：先把本配置 `async_updating=True` 再保存一次；再遍历使用该配置的 `Product`，逐个设 `product.async_updating=True` 并 `super(Product, product).save()`。
- L365-373 通过 `dojo_dispatch_task` 调度 `async_update_sla_expiration_dates_sla_config_sync(self.id, product_ids, severities=severities)`；L374-377 把内存实例的 `async_updating` 复位为 False，注释说明异步任务会自己在副本上复位，这里同步内存值以免同一实例后续 `save()` 误入“锁回滚”分支；注释中“at line 1058”是残留的旧行号。
- 新建配置（pk 为 None）不会进入重算分支，因为没有旧配置可比较；`delete()`（L379-386）只允许 `id != 1` 删除，否则抛 `ValidationError("Unable to delete default SLA Configuration")`，默认 SLA 配置的主键被硬编码为 1。
- L388-390 `get_summary()` 只拼名称与四个天数，不含 enforce 开关与 `restart_sla_on_reactivation`。


## 2. 系统设置中的 SLA 与风险接受默认值

原文件 `dojo/system_settings/models.py` L206-234：

```python
    enable_finding_sla = models.BooleanField(
        default=True,
        blank=False,
        verbose_name=_("Enable Finding SLA's"),
        help_text=_("Enables Finding SLA's for time to remediate."))

    enable_notify_sla_active = models.BooleanField(
        default=False,
        blank=False,
        verbose_name=_("Enable Notify SLA's Breach for active Findings"),
        help_text=_("Enables Notify when time to remediate according to Finding SLA's is breached for active Findings."))

    enable_notify_sla_active_verified = models.BooleanField(
        default=False,
        blank=False,
        verbose_name=_("Enable Notify SLA's Breach for active, verified Findings"),
        help_text=_("Enables Notify when time to remediate according to Finding SLA's is breached for active, verified Findings."))

    enable_notify_sla_jira_only = models.BooleanField(
        default=False,
        blank=False,
        verbose_name=_("Enable Notify SLA's Breach only for Findings linked to JIRA"),
        help_text=_("Enables Notify when time to remediate according to Finding SLA's is breached for Findings that are linked to JIRA issues. Notification is disabled for Findings not linked to JIRA issues"))

    enable_notify_sla_exponential_backoff = models.BooleanField(
        default=False,
        blank=False,
        verbose_name=_("Enable an exponential backoff strategy for SLA breach notifications."),
        help_text=_("Enable an exponential backoff strategy for SLA breach notifications, e.g. 1, 2, 4, 8, etc. Otherwise it alerts every day"))
```

- L206-210 `enable_finding_sla` 默认 True；关闭后 `set_sla_expiration_date()` 直接返回，SLA 配置变更的重算任务也会提前返回。
- L212-222 `enable_notify_sla_active`（默认 False）与 `enable_notify_sla_active_verified`（默认 False）分别控制对 active 与 active+verified Finding 的 SLA 违约通知。
- L224-228 `enable_notify_sla_jira_only` 默认 False：仅对关联了 JIRA issue 的 Finding 发送 SLA 违约通知。
- L230-234 `enable_notify_sla_exponential_backoff` 默认 False：违约通知采用 1、2、4、8……指数退避间隔，否则每天告警。这些开关的消费任务 `dojo.notifications.tasks.async_sla_compute_and_notify_task`（在 `settings.dist.py` L1141-1146 的 beat 计划中每日 07:30 运行）未归档，具体计算与发送逻辑本文未核对。


原文件 `dojo/system_settings/models.py` L256-258：

```python
    risk_acceptance_form_default_days = models.IntegerField(null=True, blank=True, default=180, help_text=_("Default expiry period for risk acceptance form."))
    risk_acceptance_notify_before_expiration = models.IntegerField(null=True, blank=True, default=10,
                    verbose_name=_("Risk acceptance expiration heads up days"), help_text=_("Notify X days before risk acceptance expires. Leave empty to disable."))
```

- L256 `risk_acceptance_form_default_days` 为可空整数，字段默认值 180；它是风险接受表单（以及 API 省略到期日时）的默认有效天数。
- L257-258 `risk_acceptance_notify_before_expiration` 可空，默认 10 天，表示到期前提前通知的天数；帮助文案写明留空可关闭提前通知，`expiration_handler` 中把 0 或空值都视为不发送预警。


原文件 `dojo/system_settings/models.py` L432-441：

```python
    sla_notify_pre_breach = models.IntegerField(
        null=True, blank=True, default=None,
        validators=[MinValueValidator(0)],
        verbose_name=_("Days before an SLA breach to notify"),
        help_text=_("Empty takes DD_SLA_NOTIFY_PRE_BREACH once, on the next read."))
    sla_notify_post_breach = models.IntegerField(
        null=True, blank=True, default=None,
        validators=[MinValueValidator(0)],
        verbose_name=_("Days after an SLA breach to keep notifying"),
        help_text=_("Empty takes DD_SLA_NOTIFY_POST_BREACH once, on the next read."))
```

- L432-436 `sla_notify_pre_breach` 可空、默认 None、校验 `MinValueValidator(0)`；帮助文案说明空值会在下次读取时取一次 `DD_SLA_NOTIFY_PRE_BREACH`。
- L437-441 `sla_notify_post_breach` 同样可空、默认 None、最小 0；空值下次读取取 `DD_SLA_NOTIFY_POST_BREACH`。这两个字段的读取与回填实现不在已归档源码中，本文只确认模型定义与约束。


## 3. Finding 的 SLA 字段、计算与违约判定

原文件 `dojo/finding/models.py` L112-121：

```python
    sla_start_date = models.DateField(
                            blank=True,
                            null=True,
                            verbose_name=_("SLA Start Date"),
                            help_text=_("(readonly)The date used as start date for SLA calculation. Set by expiring risk acceptances. Empty by default, causing a fallback to 'date'."))
    sla_expiration_date = models.DateField(
                            blank=True,
                            null=True,
                            verbose_name=_("SLA Expiration Date"),
                            help_text=_("(readonly)The date SLA expires for this finding. Empty by default, causing a fallback to 'date'."))
```

- L112-116 `sla_start_date` 可空，帮助文案称这是 SLA 计算的起始日期，由到期风险接受设置，为空时回退到 `date`；代码 `get_sla_start_date()` 确实如此实现。
- L117-121 `sla_expiration_date` 可空，帮助文案同样写“为空默认回退到 `date`”；但 L1231-1245 的 `_set_sla_expiration_date()` 没有任何对 `sla_expiration_date` 缺失时取 `date` 的回退，未计算成功时直接写入 None，见下文。


原文件 `dojo/finding/models.py` L1203-1258：

```python
    def get_sla_start_date(self):
        if self.sla_start_date:
            return self.sla_start_date
        return self.date

    def get_sla_configuration(self):
        return self.test.engagement.product.sla_configuration

    def get_sla_period(self):
        # Determine which method to use to calculate the SLA
        from dojo.utils import get_custom_method  # noqa: PLC0415 -- lazy import, avoids circular dependency
        if method := get_custom_method("FINDING_SLA_PERIOD_METHOD"):
            return method(self)
        # Run the default method
        sla_configuration = self.get_sla_configuration()
        sla_period = getattr(sla_configuration, self.severity.lower(), None)
        enforce_period = getattr(sla_configuration, str("enforce_" + self.severity.lower()), None)
        return sla_period, enforce_period

    def set_sla_expiration_date(self):
        # First check if SLA is enabled globally
        from dojo.models import System_Settings  # noqa: PLC0415 -- lazy import, avoids circular dependency
        system_settings = System_Settings.objects.get()
        if not system_settings.enable_finding_sla:
            return
        # Call the internal method to set the sla expiration date
        self._set_sla_expiration_date()

    def _set_sla_expiration_date(self):
        # some parsers provide date as a `str` instead of a `date` in which case we need to parse it #12299 on GitHub
        sla_start_date = self.get_sla_start_date()
        if sla_start_date and isinstance(sla_start_date, str):
            sla_start_date = dateutil.parser.parse(sla_start_date).date()

        sla_period, enforce_period = self.get_sla_period()
        if sla_period is not None and enforce_period:
            try:
                self.sla_expiration_date = sla_start_date + relativedelta(days=sla_period)
            except OverflowError:
                # Past the last (or before the first) representable date: clamp to it so the save succeeds.
                self.sla_expiration_date = date.max if sla_period > 0 else date.min
        else:
            self.sla_expiration_date = None

    def sla_days_remaining(self):
        if self.sla_expiration_date:
            if self.mitigated:
                mitigated_date = self.mitigated
                if isinstance(mitigated_date, datetime):
                    mitigated_date = self.mitigated.date()
                return (self.sla_expiration_date - mitigated_date).days
            return (self.sla_expiration_date - get_current_date()).days
        return None

    def sla_deadline(self):
        return self.sla_expiration_date
```

- L1203-1206 `get_sla_start_date()`：有 `sla_start_date` 返回它，否则返回 `date`（Finding 的发现日期字段）。L1208-1209 `get_sla_configuration()` 从 `test.engagement.product.sla_configuration` 取配置。
- L1211-1220 `get_sla_period()`：先查自定义方法 `FINDING_SLA_PERIOD_METHOD`，存在则由其返回 `(sla_period, enforce_period)`；否则读取 `getattr(sla_configuration, self.severity.lower(), None)` 与 `getattr(sla_configuration, "enforce_" + severity.lower(), None)`。由于模型只有 critical/high/medium/low 四档，`Info` 严重度会得到 `(None, None)`（除非自定义钩子接管）。
- L1222-1229 `set_sla_expiration_date()` 先读 `System_Settings.objects.get()`，`enable_finding_sla` 为假时直接返回，否则调用内部 `_set_sla_expiration_date()`。
- L1231-1245 `_set_sla_expiration_date()`：取起始日；若为字符串（部分解析器提供字符串日期）先用 `dateutil.parser.parse(...).date()` 解析；读取天数与 enforce；仅在 `sla_period is not None and enforce_period` 为真时写 `sla_start_date + relativedelta(days=sla_period)`，日期溢出时按天数正负钳制到 `date.max` 或 `date.min`；否则把 `sla_expiration_date` 置 None。
- L1247-1255 `sla_days_remaining()`：若 `sla_expiration_date` 为空返回 None；若 `mitigated` 为真，以 `mitigated` 的日期（datetime 先转 date）为终点相减；否则以 `get_current_date()` 为终点相减；结果不截断，已过期时为负数。L1257-1258 `sla_deadline()` 直接返回 `sla_expiration_date`。


原文件 `dojo/finding/models.py` L1565-1567：

```python
    @property
    def violates_sla(self):
        return (self.sla_expiration_date and self.sla_expiration_date < timezone.now().date())
```

- `violates_sla` 返回 `self.sla_expiration_date and self.sla_expiration_date < timezone.now().date()`：到期日为空时返回 None（在条件判断中为假），而不是布尔 False；到期日等于今天不算违约，只有严格早于今天才算。它使用 `timezone.now().date()` 而不是 `get_current_date()`，与 `sla_days_remaining()` 的取日方式不同。


## 4. SLA 重算任务与 SLA 配置界面

原文件 `dojo/sla_config/helpers.py` L10-57：

```python
@app.task
def async_update_sla_expiration_dates_sla_config_sync(sla_config_id: int, product_ids: list[int], *args, severities: list[str] | None = None, **kwargs):
    sla_config = SLA_Configuration.objects.filter(pk=sla_config_id).first()
    if sla_config is None:
        logger.info("SLA_Configuration with id %s no longer exists, skipping update", sla_config_id)
        return
    products = Product.objects.filter(pk__in=product_ids)
    if method := get_custom_method("FINDING_SLA_EXPIRATION_CALCULATION_METHOD"):
        method(sla_config, products, severities=severities)
    else:
        update_sla_expiration_dates_sla_config_sync(sla_config, products, severities=severities)


def update_sla_expiration_dates_sla_config_sync(sla_config: SLA_Configuration, products: list[Product], severities: list[str] | None = None):
    logger.info("Updating finding SLA expiration dates within the %s SLA configuration", sla_config)
    # First check if SLA is enabled globally
    system_settings = System_Settings.objects.get()
    if not system_settings.enable_finding_sla:
        return
    # update each finding that is within the SLA configuration that was saved
    findings = Finding.objects.filter(test__engagement__product__sla_configuration_id=sla_config.id)
    if products:
        findings = findings.filter(test__engagement__product__in=products)
    if severities:
        findings = findings.filter(severity__in=severities)

    findings = (
        findings.prefetch_related(
            "test",
            "test__engagement",
            "test__engagement__product",
            "test__engagement__product__sla_configuration",
        )
        .order_by("id")
        .only("id", "sla_start_date", "date", "severity", "test")
    )
    # Call the internal method so that we are not checking system settings for each finding
    mass_model_updater(Finding, findings, lambda f: f.set_sla_expiration_date(), fields=["sla_expiration_date"])

    # reset the async updating flag to false for all products using this sla config
    # use update as we don't want save() and signals to be triggered
    products.update(async_updating=False)

    # reset the async updating flag to false for this sla config: that one column only, so an edit
    # saved while the update ran is not overwritten with the configuration as it was loaded
    sla_config.async_updating = False
    SLA_Configuration.objects.filter(id=sla_config.id).update(async_updating=False)
    logger.info("DONE Updating finding SLA expiration dates within the %s SLA configuration", sla_config)
```

- L10-15 Celery 任务 `async_update_sla_expiration_dates_sla_config_sync` 先按 id 取 SLA 配置；配置已不存在时记 info 并直接 return。该分支不会复位 Product 上可能已置真的 `async_updating` 标志（静态观察，未实测）。
- L16-20 取 `Product.objects.filter(pk__in=product_ids)`；若配置了自定义方法 `FINDING_SLA_EXPIRATION_CALCULATION_METHOD` 则调用它，否则调用 `update_sla_expiration_dates_sla_config_sync`。
- L23-34 `update_sla_expiration_dates_sla_config_sync`：先读 `System_Settings`，若 `enable_finding_sla` 为假立刻 return；随后按 `test__engagement__product__sla_configuration_id=sla_config.id` 过滤 Finding，若传入 `products` 再限定这些 Product，若传入 `severities` 再限定严重度。L27-28 的提前 return 发生在 L51-56 复位 `async_updating` 之前，静态推断在重算期间关闭全局 SLA 开关可能让标志停在 True（未实测，也未见补偿任务）。
- L36-45 查询预取 `test`、`test__engagement`、`test__engagement__product`、`test__engagement__product__sla_configuration`，按 id 排序，只加载 `id`、`sla_start_date`、`date`、`severity`、`test` 五列。
- L46-47 注释称“调用内部方法以免为每个 Finding 检查系统设置”，但 lambda 实际调用的是公开的 `f.set_sla_expiration_date()`；公开方法（`finding/models.py` L1222-1229）每次都会执行 `System_Settings.objects.get()` 并检查 `enable_finding_sla`。是否因 `System_Settings` 管理器缓存而不产生实际查询，本篇未核对也未实测。
- L49-56 用 `products.update(async_updating=False)` 批量复位所有 Product 的标志（绕过 save 与信号）；再把配置对象内存值设为 False，并用 `SLA_Configuration.objects.filter(id=...).update(async_updating=False)` 只更新这一列，注释说明这样不会覆盖重算期间另一次编辑保存的配置内容。


原文件 `dojo/sla_config/views.py` L37-84：

```python
def edit_sla_config(request, slaid):
    sla_config = SLA_Configuration.objects.get(pk=slaid)

    if request.method == "POST" and request.POST.get("delete"):
        if sla_config.id != 1:
            if Product.objects.filter(sla_configuration=sla_config).count():
                msg = f'The "{sla_config}" SLA configuration could not be deleted, as it is currently in use by one or more products.'
                messages.add_message(request,
                                    messages.ERROR,
                                    msg,
                                    extra_tags="alert-warning")
            else:
                user_has_configuration_permission_or_403(
                    request.user, "dojo.delete_sla_configuration")
                sla_config.delete()
                messages.add_message(request,
                                    messages.SUCCESS,
                                    _("SLA Configuration Deleted."),
                                    extra_tags="alert-success")
            return HttpResponseRedirect(reverse("sla_config"))
        messages.add_message(request,
                             messages.ERROR,
                             _("The Default SLA Configuration cannot be deleted."),
                             extra_tags="alert-danger")
        return HttpResponseRedirect(reverse("sla_config"))

    if request.method == "POST":
        form = SLAConfigForm(request.POST, instance=sla_config)
        if form.is_valid():
            form.save(commit=True)
            messages.add_message(request,
                                 messages.SUCCESS,
                                 _("SLA configuration successfully updated. All SLA expiration dates for findings within this SLA configuration will be recalculated asynchronously."),
                                 extra_tags="alert-success")
            return HttpResponseRedirect(reverse("sla_config"))
    else:
        form = SLAConfigForm(instance=sla_config)

    add_breadcrumb(
        title="Edit SLA Configuration",
        top_level=False,
        request=request)

    return render(request,
                  "dojo/edit_sla_config.html",
                  {
                      "form": form,
                  })
```

- L37-38 `edit_sla_config(request, slaid)` 先按 pk 取配置对象。L40-61 POST 带 `delete` 参数时进入删除分支：若 `sla_config.id != 1` 且没有任何 Product 使用该配置，才调用 `user_has_configuration_permission_or_403(request.user, "dojo.delete_sla_configuration")` 并删除、提示成功；若仍被 Product 使用只提示错误；默认配置（id==1）直接提示不能删除并跳回列表。权限检查在用途检查之后，且只在实际删除前执行。
- L63-71 普通 POST 用 `SLAConfigForm` 绑定现有实例，`form.is_valid()` 后 `form.save(commit=True)`，成功消息写明“该 SLA 配置下所有 Finding 的 SLA 到期日将异步重算”，然后重定向；GET 时用实例构造表单并渲染模板 `dojo/edit_sla_config.html`。
- 新建入口 `new_sla_config`（L17-34）与列表页 `sla_config`（L87 起）未摘录；视图层的表单校验细节（例如天数范围如何在表单上报错）在未归档的 `SLAConfigForm` 中，本文只确认模型字段验证器与这里的保存/删除流程。


## 5. `Risk_Acceptance` 模型

原文件 `dojo/risk_acceptance/models.py` L14-65：

```python
class Risk_Acceptance(models.Model):
    TREATMENT_ACCEPT = "A"
    TREATMENT_AVOID = "V"
    TREATMENT_MITIGATE = "M"
    TREATMENT_FIX = "F"
    TREATMENT_TRANSFER = "T"

    TREATMENT_TRANSLATIONS = {
        TREATMENT_ACCEPT: _("Accept (The risk is acknowledged, yet remains)"),
        TREATMENT_AVOID: _("Avoid (Do not engage with whatever creates the risk)"),
        TREATMENT_MITIGATE: _("Mitigate (The risk still exists, yet compensating controls make it less of a threat)"),
        TREATMENT_FIX: _("Fix (The risk is eradicated)"),
        TREATMENT_TRANSFER: _("Transfer (The risk is transferred to a 3rd party)"),
    }

    TREATMENT_CHOICES = [
        (TREATMENT_ACCEPT, TREATMENT_TRANSLATIONS[TREATMENT_ACCEPT]),
        (TREATMENT_AVOID, TREATMENT_TRANSLATIONS[TREATMENT_AVOID]),
        (TREATMENT_MITIGATE, TREATMENT_TRANSLATIONS[TREATMENT_MITIGATE]),
        (TREATMENT_FIX, TREATMENT_TRANSLATIONS[TREATMENT_FIX]),
        (TREATMENT_TRANSFER, TREATMENT_TRANSLATIONS[TREATMENT_TRANSFER]),
    ]

    name = models.CharField(max_length=300, null=False, blank=False, help_text=_("Descriptive name which in the future may also be used to group risk acceptances together across engagements and products"))

    accepted_findings = models.ManyToManyField("dojo.Finding")

    recommendation = models.CharField(choices=TREATMENT_CHOICES, max_length=2, null=False, default=TREATMENT_FIX, help_text=_("Recommendation from the security team."), verbose_name=_("Security Recommendation"))

    recommendation_details = models.TextField(null=True,
                                      blank=True,
                                      help_text=_("Explanation of security recommendation"), verbose_name=_("Security Recommendation Details"))

    decision = models.CharField(choices=TREATMENT_CHOICES, max_length=2, null=False, default=TREATMENT_ACCEPT, help_text=_("Risk treatment decision by risk owner"))
    decision_details = models.TextField(default=None, blank=True, null=True, help_text=_("If a compensating control exists to mitigate the finding or reduce risk, then list the compensating control(s)."))

    accepted_by = models.CharField(max_length=200, default=None, null=True, blank=True, verbose_name=_("Accepted By"), help_text=_("The person that accepts the risk, can be outside of DefectDojo."))
    path = models.FileField(upload_to="risk/%Y/%m/%d",
                            editable=True, null=True,
                            blank=True, verbose_name=_("Proof"))
    owner = models.ForeignKey("dojo.Dojo_User", editable=True, on_delete=models.RESTRICT, help_text=_("User in DefectDojo owning this acceptance. Only the owner and staff users can edit the risk acceptance."))

    expiration_date = models.DateTimeField(default=None, null=True, blank=True, help_text=_("When the risk acceptance expires, the findings will be reactivated (unless disabled below)."))
    expiration_date_warned = models.DateTimeField(default=None, null=True, blank=True, help_text=_("(readonly) Date at which notice about the risk acceptance expiration was sent."))
    expiration_date_handled = models.DateTimeField(default=None, null=True, blank=True, help_text=_("(readonly) When the risk acceptance expiration was handled (manually or by the daily job)."))
    reactivate_expired = models.BooleanField(null=False, blank=False, default=True, verbose_name=_("Reactivate findings on expiration"), help_text=_("Reactivate findings when risk acceptance expires?"))
    restart_sla_expired = models.BooleanField(default=False, null=False, verbose_name=_("Restart SLA on expiration"), help_text=_("When enabled, the SLA for findings is restarted when the risk acceptance expires."))
    restore_verified_expired = models.BooleanField(default=False, null=False, verbose_name=_("Restore Verified on expiration"), help_text=_("When enabled, reactivated findings are also marked Verified when the risk acceptance expires. Only applies when 'Reactivate findings on expiration' is enabled."))

    notes = models.ManyToManyField("dojo.Notes", editable=False)
    created = models.DateTimeField(auto_now_add=True, null=False)
    updated = models.DateTimeField(auto_now=True, editable=False)
```

- L15-35 五种处理方式常量 A/V/M/F/T（Accept/Avoid/Mitigate/Fix/Transfer）及 `TREATMENT_TRANSLATIONS`、`TREATMENT_CHOICES`；`recommendation` 默认 F，`decision` 默认 A。
- L37-54 `name` 最长 300；`accepted_findings` 为指向 Finding 的多对多；`recommendation_details`、`decision_details` 可空文本；`accepted_by` 最长 200、可空，帮助文案说明接受风险的人可以在 DefectDojo 之外；`path` 为上传到 `risk/%Y/%m/%d` 的证明文件，可空；`owner` 外键到 `Dojo_User`、`on_delete=RESTRICT`，帮助文案称只有 owner 与 staff 可编辑该风险接受。
- L56-61 到期相关字段：`expiration_date` 可空；`expiration_date_warned` 与 `expiration_date_handled` 可空且标注只读；`reactivate_expired` 默认 True；`restart_sla_expired` 默认 False；`restore_verified_expired` 默认 False（帮助文案说明只在 `reactivate_expired` 开启时适用）。
- L63-65 `notes` 多对多到 Notes（不可编辑），`created` 自动创建时间，`updated` 自动更新时间。模型自身有独立主键与数据表；`engagement` 是 L96-102 的属性，通过 `Engagement.risk_acceptance` 多对多反向关系取第一个 Engagement，可能为 None。
- L91-93 `is_expired` 定义为 `expiration_date_handled is not None`，不是用当前时间与 `expiration_date` 比较；L76-78 `name_and_expiration_info` 用该属性拼“expired/expires/Never”。L104-122 `copy()` 复制证明文件内容、Notes，并在给定目标 Engagement 时按 `hash_code` 找到该 Engagement 下 `risk_accepted=True` 的 Finding 设为成员（未逐行摘录）。


## 6. 风险接受到期、恢复、删除与成员释放

原文件 `dojo/risk_acceptance/helper.py` L23-40：

```python
# Mirrors the System_Settings.risk_acceptance_form_default_days column default. The column is
# nullable, and get_system_setting() only substitutes its own default when the attribute is
# missing entirely - a null column still returns None - so every caller needs this fallback to
# avoid doing arithmetic with None.
DEFAULT_RISK_ACCEPTANCE_EXPIRATION_DAYS = 180


def expiration_days() -> int:
    """Return the configured expiry window in days, falling back when the setting is unset."""
    configured = get_system_setting("risk_acceptance_form_default_days")
    if configured is None:
        return DEFAULT_RISK_ACCEPTANCE_EXPIRATION_DAYS
    return configured


def default_expiration_date():
    """Return the expiration date a risk acceptance gets when nobody asked for a specific one."""
    return timezone.now() + relativedelta(days=expiration_days())
```

- L23-27 常量 `DEFAULT_RISK_ACCEPTANCE_EXPIRATION_DAYS = 180`，与 `System_Settings.risk_acceptance_form_default_days` 的列默认值一致；注释说明该列可为 null，而 `get_system_setting()` 只在属性完全缺失时替换默认值，null 仍返回 None，所以所有调用方都需要这里的兜底。
- L30-35 `expiration_days()` 读取设置值，为 None 时返回 180，否则原样返回（0 会返回 0）。L38-40 `default_expiration_date()` 返回 `timezone.now() + relativedelta(days=expiration_days())`。


原文件 `dojo/risk_acceptance/helper.py` L107-137：

```python
def expire_now(risk_acceptance, user=None, reason=None, run=None):
    """
    Expire a risk acceptance now: reactivate its findings if it says so, comment on their tickets and notify.

    :param run: The scheduled run this expiry is part of (see ExpirationRun), which then sends the comments and
        the notification once for the whole run. None sends them now, for this acceptance alone.
    """
    # One transaction, so the acceptance stays locked from the read of its members until it is stamped expired.
    with transaction.atomic():
        reactivated_findings = _expire_now(risk_acceptance, user=user, reason=reason, run=run)
    if reactivated_findings is None:
        return

    # the expiry above is the job here, the notification below is best effort
    engagement = engagement_to_notify_about(risk_acceptance)
    if engagement is None:
        return

    accepted_findings = risk_acceptance.accepted_findings.all()
    title = "Risk acceptance with " + str(len(accepted_findings)) + " accepted findings has expired for " + \
            str(engagement.product) + ": " + str(engagement.name)

    notification = {
        "event": "risk_acceptance_expiration", "title": title, "risk_acceptance": risk_acceptance,
        "accepted_findings": accepted_findings, "reactivated_findings": reactivated_findings, "engagement": engagement,
        "product": engagement.product, "url": reverse("view_risk_acceptance", args=(engagement.id, risk_acceptance.id)),
    }
    if run is None:
        create_notification(**notification)
    else:
        run.notify(notification)
```

- L107-118 `expire_now(risk_acceptance, user=None, reason=None, run=None)` 在一个 `transaction.atomic()` 中调用 `_expire_now`；若返回 None（已被处理）则直接返回，不发送通知。
- L120-123 通过 `engagement_to_notify_about` 找通知目标 Engagement；找不到（既无关联 Engagement 也无任何成员）时记 warning 并返回，到期本身已在上一步提交。
- L125-137 组装通知标题与字典（事件 `risk_acceptance_expiration`、RA、accepted_findings、reactivated_findings、engagement、product、URL）；`run is None` 时立即 `create_notification(**notification)`，否则交给 `run.notify(notification)` 汇总到整轮运行结束时发送。


原文件 `dojo/risk_acceptance/helper.py` L140-198：

```python
def _expire_now(risk_acceptance, user=None, reason=None, run=None):
    # The acceptance is locked and read again before its members are: a write adding findings to it in another
    # transaction either commits first, and its findings are read and reactivated here, or waits for this expiry
    # and then finds the acceptance expired. Read without the lock (or from the members the caller prefetched),
    # a finding added at that moment stays risk accepted inside an expired acceptance, and nothing visits it again.
    risk_acceptance.refresh_from_db(from_queryset=Risk_Acceptance.objects.select_for_update())
    if risk_acceptance.expiration_date_handled is not None:
        # Expired while this waited for the lock (a manual expire and the scheduled run, or two manual expires):
        # it is not expired a second time, so its date, note, comments and notification are not repeated.
        logger.info("Risk acceptance %i:%s was expired while this expiry waited, nothing to do", risk_acceptance.id, risk_acceptance)
        return None
    prefetch_related_objects([risk_acceptance], *EXPIRATION_PREFETCH)
    logger.info("Expiring risk acceptance %i:%s with %i findings", risk_acceptance.id, risk_acceptance, risk_acceptance.accepted_findings.count())

    reactivated_findings = []
    if risk_acceptance.reactivate_expired:
        for finding in risk_acceptance.accepted_findings.all():
            if finding.duplicate and not finding.risk_accepted:
                # A duplicate the acceptance never accepted (see not_held): it was not inactive because of the
                # acceptance, so its expiry has nothing to give back.
                logger.debug("%i:%s: duplicate never accepted, no changes made.", finding.id, finding)
            elif not finding.active:  # not sure why this is important
                logger.debug("%i:%s: unaccepting/reactivating finding.", finding.id, finding)
                finding.active = True
                finding.risk_accepted = False

                # Restore Verified so the finding returns to "Active, Verified" rather than
                # keeping the (usually unverified) state it had while risk accepted. Opt-in,
                # because the pre-acceptance verified value is not tracked and some workflows
                # rely on reactivated findings staying unverified until re-triaged.
                if risk_acceptance.restore_verified_expired:
                    finding.verified = True

                # Update any endpoint statuses on each of the findings
                update_endpoint_statuses(finding, accept_risk=False)

                if risk_acceptance.restart_sla_expired:
                    finding.sla_start_date = timezone.now().date()
                # this method both saves and pushed to JIRA (no other post processing)
                finding.save(dedupe_option=False)
                push_to_jira_after_commit(finding, "expiration of risk acceptance")

                reactivated_findings.append(finding)
            else:
                logger.debug("%i:%s already active, no changes made.", finding.id, finding)

        # best effort JIRA integration, no status changes, just a comment, sent once the expiry is committed
        if run is None:
            members = list(risk_acceptance.accepted_findings.all())
            transaction.on_commit(lambda: post_jira_comments(risk_acceptance, members, expiration_message_creator))
        else:
            run.comment(risk_acceptance, risk_acceptance.accepted_findings.all())

    risk_acceptance.expiration_date = timezone.now()
    risk_acceptance.expiration_date_handled = timezone.now()
    risk_acceptance.save()

    note_on_risk_acceptance(risk_acceptance, user, "expired", reason=reason)
    return reactivated_findings
```

- L141-150 进入后先 `refresh_from_db(from_queryset=Risk_Acceptance.objects.select_for_update())` 锁住风险接受行并重读；若 `expiration_date_handled is not None`（在等锁期间已被手动到期或并发任务到期），记 info 并返回 None，保证日期、note、评论与通知不重复。
- L151-152 预取 `EXPIRATION_PREFETCH`（成员、成员 Jira issue、engagement、Jira project/instance），记录待处理数量。
- L155-184 仅当 `reactivate_expired` 为真时遍历成员：若成员是 duplicate 且 `risk_accepted` 为假则跳过（它从未被该接受真正接受，到期无须恢复）；否则仅对 `not finding.active` 的成员执行：`active=True`、`risk_accepted=False`；若 `restore_verified_expired` 为真则 `verified=True`（帮助文案与注释说明是否恢复 Verified 需显式开启，因为接受前的 verified 值未被记录）；调用 `update_endpoint_statuses(finding, accept_risk=False)`；若 `restart_sla_expired` 为真把 `sla_start_date` 设为 `timezone.now().date()`；`finding.save(dedupe_option=False)`；`push_to_jira_after_commit(...)`；加入 `reactivated_findings`。若成员已是 active 只记 debug“already active, no changes made”，不清理其 `risk_accepted` 标志（静态观察，针对成员 active 且 risk_accepted 为真的不一致状态）。
- L186-191 Jira 评论：`run is None` 时用 `transaction.on_commit` 提交后发送 `post_jira_comments(..., expiration_message_creator)`；否则交给 `run.comment(risk_acceptance, members)` 汇总。
- L193-198 无论成员是否恢复，都把 `expiration_date` 与 `expiration_date_handled` 设为当前时间并保存（原到期时间被实际处理时间覆盖），随后调用 `note_on_risk_acceptance(..., "expired", reason=reason)`（无 user 时跳过，见 L89-104），返回被重新激活的成员列表。`reactivate_expired` 为假时整个恢复循环被跳过，成员保持原状态，仅把 RA 标记为已处理并记 note。


`findings_accepted_elsewhere`（L201-218）：查询“另一个未处理（`expiration_date_handled__isnull=True`）且包含该成员的风险接受”作为 `in_another`；若当前 RA `reactivate_expired` 为真，再把成员自身 `risk_accepted=True` 也算作“被别处接受”。返回同时满足 `risk_accepted=True` 与 `held` 的成员。`findings_closed_since_expiry`（L221-237）：若当前 RA 不恢复到期成员则返回空；否则返回 `risk_accepted=False` 且满足 `is_mitigated`、`false_p`、`out_of_scope` 或 `duplicate=True 且 active=False` 任一条件的成员。

原文件 `dojo/risk_acceptance/helper.py` L240-307：

```python
def reinstate(risk_acceptance, old_expiration_date, user=None, reason=None):
    # One transaction, so the locks below hold until the reinstate is written. The acceptance is locked before its
    # members, the order expire_now takes them in, so a reinstate and an expiry of the same acceptance queue
    # instead of deadlocking.
    with transaction.atomic():
        list(Risk_Acceptance.objects.select_for_update().filter(pk=risk_acceptance.pk).values_list("pk", flat=True))
        _reinstate(risk_acceptance, old_expiration_date, user=user, reason=reason)


def _reinstate(risk_acceptance, old_expiration_date, user=None, reason=None):
    if risk_acceptance.expiration_date_handled:
        # The members are read under a lock, in id order: another write accepting one of them at the same
        # moment waits for this reinstate (or this reinstate for it), so the member is either left out or
        # re-accepted, never both.
        member_ids = list(risk_acceptance.accepted_findings.values_list("id", flat=True))
        list(Finding.objects.select_for_update().filter(id__in=member_ids).order_by("id").values_list("id", flat=True))
        # A member accepted elsewhere since the expiry stays where it is: reinstating would otherwise list it
        # in two acceptances, and expiring or removing either one later would clear the flag the other relies on.
        if accepted_elsewhere := list(findings_accepted_elsewhere(risk_acceptance)):
            logger.info(
                "Reinstating risk acceptance %i:%s leaves out %i findings accepted elsewhere since it expired",
                risk_acceptance.id,
                risk_acceptance,
                len(accepted_elsewhere),
            )
            risk_acceptance.accepted_findings.remove(*accepted_elsewhere)
        # A member closed since the expiry, or a duplicate the acceptance never accepted, stays as it is and leaves too.
        if closed_since := list(findings_closed_since_expiry(risk_acceptance)):
            logger.info(
                "Reinstating risk acceptance %i:%s leaves out %i findings closed since it expired or never accepted",
                risk_acceptance.id,
                risk_acceptance,
                len(closed_since),
            )
            risk_acceptance.accepted_findings.remove(*closed_since)
        logger.info("Reinstating risk acceptance %i:%s with %i findings", risk_acceptance.id, risk_acceptance, risk_acceptance.accepted_findings.count())

        # The "Reinstate" button has no date to offer and passes the expiration date
        # unchanged, so fall back to the configured default for it. The edit form and
        # the API only reach this point because the caller supplied a new date, which
        # is already on the instance - recomputing the default would throw it away.
        if risk_acceptance.expiration_date == old_expiration_date:
            risk_acceptance.expiration_date = default_expiration_date()

        reinstated_findings = []
        for finding in risk_acceptance.accepted_findings.all():
            if finding.active:
                logger.debug("%i:%s: accepting a.k.a. deactivating finding", finding.id, finding)
                finding.active = False
                finding.risk_accepted = True
                # Update any endpoint statuses on each of the findings
                update_endpoint_statuses(finding, accept_risk=True)
                # this method both saves and pushed to JIRA (no other post processing)
                finding.save(dedupe_option=False)
                push_to_jira_after_commit(finding, "reinstating risk acceptance")
                reinstated_findings.append(finding)
            else:
                logger.debug("%i:%s: already inactive, not making any changes", finding.id, finding)

        # best effort JIRA integration, no status changes, just a comment
        members = list(risk_acceptance.accepted_findings.all())
        transaction.on_commit(lambda: post_jira_comments(risk_acceptance, members, reinstation_message_creator))

        note_on_risk_acceptance(risk_acceptance, user, "reinstated", reason=reason)

    risk_acceptance.expiration_date_handled = None
    risk_acceptance.expiration_date_warned = None
    risk_acceptance.save()
```

- L240-247 `reinstate(risk_acceptance, old_expiration_date, user=None, reason=None)` 在 `transaction.atomic()` 中先对风险接受行 `select_for_update` 加锁（只取 pk 以触发锁），再调用 `_reinstate`；注释说明加锁顺序与 `_expire_now` 一致（先 RA 后成员），避免恢复与到期并发死锁。
- L250-255 `_reinstate` 仅在 `expiration_date_handled` 为真时进入成员处理：先按 id 列出成员并 `Finding.objects.select_for_update().filter(id__in=...).order_by("id")` 锁住，保证成员要么被排除要么被重新接受，不会同时发生。
- L256-265 移除“到期后已在别处被接受”的成员（`findings_accepted_elsewhere`），避免同一成员出现在两个风险接受中，之后任一到期/移除都不会清掉另一个依赖的标志。L266-274 移除“到期后已被关闭或从未被接受”的成员（`findings_closed_since_expiry`），使其保持关闭/非活动。
- L277-282 若传入的 `expiration_date` 仍等于 `old_expiration_date`（例如 Reinstate 按钮没有提供新日期），改用 `default_expiration_date()`；编辑表单或 API 提供的新日期已经写在实例上，不相等时保留。
- L284-301 遍历剩余成员：对 `finding.active` 为真的执行 `active=False`、`risk_accepted=True`、`update_endpoint_statuses(accept_risk=True)`、`finding.save(dedupe_option=False)`、`push_to_jira_after_commit(...)` 并收集；已 inactive 的只记 debug。随后在提交后发 Jira 恢复评论，并调用 `note_on_risk_acceptance(..., "reinstated", reason=reason)`。
- L305-307 位于 `if expiration_date_handled:` 块之外（缩进与 L250 同级）：无论此前是否已处理，都会把 `expiration_date_handled` 与 `expiration_date_warned` 清为 None 并保存。对未过期的 RA 调用恢复通常只是清空本来就为空的标志；对已过期 RA 则完成恢复状态落库。


原文件 `dojo/risk_acceptance/helper.py` L310-351：

```python
def closed_for_another_reason(finding: Finding) -> bool:
    """
    Whether a finding is closed for a reason other than a risk acceptance: mitigated, false positive or out of scope.

    An acceptance that reactivates its findings clears their ``risk_accepted`` flag on expiry but keeps them as
    members, so a member can be closed afterwards and stay listed. Such a member is not inactive because of the
    acceptance, so taking it out of the acceptance must not reopen it.
    """
    return bool(finding.is_mitigated or finding.mitigated or finding.false_p or finding.out_of_scope)


def not_held(finding: Finding) -> bool:
    """
    Whether a member is inactive on its own account rather than because its acceptance holds it.

    That is a member closed for another reason (see closed_for_another_reason), or a duplicate the acceptance never
    accepted: add_findings_to_risk_acceptance leaves a duplicate that is not risk accepted as it is while it stays a
    member. Neither comes back active when it leaves the acceptance or the acceptance expires. Read it before the
    finding's risk accepted flag is cleared.
    """
    return closed_for_another_reason(finding) or (finding.duplicate and not finding.risk_accepted)


def release_finding(finding: Finding) -> None:
    """
    Take a risk acceptance off a finding that leaves it, without saving.

    A finding the acceptance held comes back active, and its endpoint statuses with it. A member it does not hold (see
    not_held) keeps its active value: one closed for another reason stays closed with its close fields (setting it
    active would make its save clear the close), and a duplicate the acceptance never accepted stays inactive. Its
    endpoint statuses only lose their risk accepted flag.
    """
    held = not not_held(finding)
    finding.risk_accepted = False
    if held:
        finding.active = True
        update_endpoint_statuses(finding, accept_risk=False)
        return
    for status in finding.status_finding.filter(risk_accepted=True):
        status.risk_accepted = False
        status.last_modified = timezone.now()
        status.save()
```

- L310-318 `closed_for_another_reason(finding)`：`is_mitigated`、`mitigated`（时间非空）、`false_p`、`out_of_scope` 任一为真即返回 True，表示 Finding 因风险接受之外的原因关闭。
- L321-330 `not_held(finding)`：`closed_for_another_reason` 为真，或 `duplicate` 为真且 `risk_accepted` 为假（该接受从未真正接受它）；必须在清除 `risk_accepted` 之前读取。L333-342 `release_finding` 先计算 `held = not not_held(finding)`，再无条件把 `risk_accepted` 置 False。
- L343-351 若 `held` 为真：把 `active` 置 True，调用 `update_endpoint_statuses(accept_risk=False)` 并返回；若不被该接受持有（已因其他原因关闭或从未被接受的重复件），保持 `active` 原值，只遍历 `status_finding.filter(risk_accepted=True)` 清除旧端点状态的 `risk_accepted`、更新 `last_modified` 并保存。


原文件 `dojo/risk_acceptance/helper.py` L354-380：

```python
def delete(eng, risk_acceptance):
    # Read the members from the database, not through the acceptance: a caller can hold it with its members prefetched
    # (expire_now prefetches them), and a member closed since then would be judged and saved from that stale copy,
    # reopening it.
    findings = list(Finding.objects.filter(risk_acceptance=risk_acceptance).order_by("id"))
    for finding in findings:
        release_finding(finding)
        finding.save(dedupe_option=False)

    # best effort jira integration, no status changes
    post_jira_comments(risk_acceptance, findings, unaccepted_message_creator)

    risk_acceptance.accepted_findings.clear()
    eng.risk_acceptance.remove(risk_acceptance)
    eng.save()

    delete_proof(risk_acceptance)
    risk_acceptance.delete()


def delete_proof(risk_acceptance):
    proof = risk_acceptance.path
    if proof and Risk_Acceptance.objects.filter(path=proof.name).exclude(pk=risk_acceptance.pk).exists():
        risk_acceptance.path = None
        risk_acceptance.save()
        return
    proof.delete()
```

- L354-371 `delete(eng, risk_acceptance)`：刻意从数据库读取成员 `Finding.objects.filter(risk_acceptance=risk_acceptance).order_by("id")`，而不是使用可能已被预取的 acceptances 关系（注释说明预取副本可能已过时，会把到期后已关闭的成员误判并重新打开）；逐个 `release_finding` 并 `save(dedupe_option=False)`；发送 Jira 取消接受评论；清空 `accepted_findings`；从 `eng.risk_acceptance` 移除该 RA 并保存 Engagement；调用 `delete_proof`；删除 RA。
- L374-380 `delete_proof`：取 `risk_acceptance.path`；若证明文件存在且还有别的 RA 引用同一 `path.name`（排除自身 pk），只把本 RA 的 `path` 置 None 并保存，不删共享文件；否则调用 `proof.delete()` 删除文件。


原文件 `dojo/risk_acceptance/helper.py` L406-430：

```python
def add_findings_to_risk_acceptance(user: Dojo_User, risk_acceptance: Risk_Acceptance, findings: list[Finding]) -> None:
    for finding in findings:
        if not finding.duplicate or finding.risk_accepted:
            finding.active = False
            finding.risk_accepted = True
            finding.save(dedupe_option=False)
            # Update any endpoint statuses on each of the findings
            update_endpoint_statuses(finding, accept_risk=True)

            risk_acceptance.accepted_findings.add(finding)
            push_to_jira_after_commit(finding, "adding to risk acceptance")

        # Add a note to reflect that the finding was removed from the risk acceptance
        if user is not None:
            finding.notes.add(Notes.objects.create(
                entry=(
                    f"{Dojo_User.generate_full_name(user)} ({user.id}) added this finding to the risk acceptance: "
                    f'"{risk_acceptance.name}" ({get_view_risk_acceptance(risk_acceptance)})'
                ),
                author=user,
            ))
    risk_acceptance.save()
    # best effort jira integration, no status changes
    findings = list(findings)
    transaction.on_commit(lambda: post_jira_comments(risk_acceptance, findings, accepted_message_creator))
```

- L406-416 对每个成员：若 `not finding.duplicate or finding.risk_accepted`（非重复件，或已处于风险接受的重复件），设 `active=False`、`risk_accepted=True`，`save(dedupe_option=False)`，调用 `update_endpoint_statuses(finding, accept_risk=True)`，加入 `risk_acceptance.accepted_findings`，并登记提交后推送 Jira；若重复件且未被接受则跳过状态与成员写入。
- L418-426 若 `user` 非空，为该 Finding 添加一条 note：“<用户全名> (<id>) added this finding to the risk acceptance: "<名称>" (<链接>)”；note 的创建在循环内、位于上面的条件块之外。
- L427-430 循环结束后保存 `risk_acceptance`；把 `findings` 重新转为列表（兼容传入 QuerySet 的情况），并 `transaction.on_commit` 发送 Jira 接受评论。


`accept_findings_in_bulk(user, risk_acceptance, finding_ids)`（L452-551，未逐段摘录）是 `add_findings_to_risk_acceptance` 的集合式版本，供批量接受 API 使用：文档串称最终状态与逐条 helper 相同（非活动且风险接受、端点状态 mitigated 与 risk_accepted、一条命名该 RA 的 note、pre_save/post_save 信号、去重关闭的保存后工作如误报历史与产品评分、Jira 推送与评论），但写库固定为常数条语句。实现上先锁定并载入 findings，模拟设置状态并发送 `pre_save` 信号，若只有状态字段变化则一条 `update(**status_values)`，否则 `bulk_update(..., batch_size=500)`；随后发送 `post_save`，批量更新 `Endpoint_Status`，批量创建 note 与关联（并手动发送 Notes 的保存信号和 m2m_changed），对含 Jira issue 的 Finding 登记推送，事务提交后发评论，最后在事务外按开关执行误报历史与产品评分调度。`BULK_ACCEPT_BATCH_SIZE = 500` 见 L446。

## 7. Simple Risk Acceptance 与解除风险接受

原文件 `dojo/risk_acceptance/helper.py` L963-986：

```python
def simple_risk_accept(user: Dojo_User, finding: Finding, *, perform_save=True) -> None:
    if not finding.test.engagement.product.enable_simple_risk_acceptance:
        raise PermissionDenied

    logger.debug("accepting finding %i:%s", finding.id, finding)
    finding.risk_accepted = True
    # risk accepted, so finding no longer considered active
    finding.active = False
    # Update any endpoint statuses on each of the findings
    update_endpoint_statuses(finding, accept_risk=True)
    if perform_save:
        finding.save(dedupe_option=False)
    # post_jira_comment might reload from database so see unaccepted finding. but the comment
    # only contains some text so that's ok
    if jira_services.is_push_all_issues(finding) or jira_services.is_keep_in_sync(finding):
        jira_services.push(finding)

    post_jira_comment(finding, accepted_message_creator)
    # Add a note to reflect that the finding was removed from the risk acceptance
    if user is not None:
        finding.notes.add(Notes.objects.create(
            entry=(f"{Dojo_User.generate_full_name(user)} ({user.id}) has risk accepted this finding"),
            author=user,
        ))
```

- L963-965 若 Finding 所属 Product 的 `enable_simple_risk_acceptance` 为假直接抛 `PermissionDenied`；简单风险接受没有独立的风险接受对象，也不设置到期日。
- L967-974 设 `risk_accepted=True`、`active=False`，调用 `update_endpoint_statuses(finding, accept_risk=True)`；`perform_save` 为真时 `finding.save(dedupe_option=False)`。
- L975-986 若 Jira 配置为推送全部 issue 或保持同步，调用 `jira_services.push(finding)`；再发 Jira 接受评论；若 `user` 非空添加 note“<用户> (<id>) has risk accepted this finding”。


原文件 `dojo/risk_acceptance/helper.py` L989-1028：

```python
def risk_unaccept(user: Dojo_User, finding: Finding, *, perform_save=True, post_comments=True, reason=None, source=None) -> None:
    """
    Drop a finding's risk acceptance.

    `source` names the mechanism that did it (for example the reimporter closing a fixed
    finding) and `reason` carries free text. Both end up in the note left on the finding,
    which is the only record that survives - the membership row itself is removed.
    """
    logger.debug("unaccepting finding %i:%s if it is currently risk accepted", finding.id, finding)
    if finding.risk_accepted:
        logger.debug("unaccepting finding %i:%s", finding.id, finding)
        # removing from ManyToMany will not fail for non-existing entries
        remove_from_any_risk_acceptance(finding)
        if not finding.mitigated and not finding.false_p and not finding.out_of_scope:
            finding.active = True
        finding.risk_accepted = False
        # Update any endpoint statuses on each of the findings
        update_endpoint_statuses(finding, accept_risk=False)
        if perform_save:
            logger.debug("saving unaccepted finding %i:%s", finding.id, finding)
            finding.save(dedupe_option=False)

        # post_jira_comment might reload from database so see unaccepted finding. but the comment
        # only contains some text so that's ok
        if post_comments:
            post_jira_comment(finding, unaccepted_message_creator)

        # Update the JIRA obect for this finding
        if jira_services.is_push_all_issues(finding) or jira_services.is_keep_in_sync(finding):
            jira_services.push(finding)

        # Add a note to reflect that the finding was removed from the risk acceptance
        if user is not None:
            finding.notes.add(Notes.objects.create(
                entry=(
                    f"{Dojo_User.generate_full_name(user)} ({user.id}) removed a risk exception from this finding"
                    f"{describe_cause(reason=reason, source=source)}"
                ),
                author=user,
            ))
```

- L989-1001 `risk_unaccept(user, finding, *, perform_save=True, post_comments=True, reason=None, source=None)`：仅当 `finding.risk_accepted` 为真时动作；先 `remove_from_any_risk_acceptance(finding)`（遍历 `finding.risk_acceptance_set.all()` 逐个从 `accepted_findings` 移除，L1043-1045）。`reason` 与 `source` 会写入给 Finding 的 note（文档串说明这是成员关系被删除后唯一留存的记录）。
- L1002-1009 若 Finding 既未 mitigated、也非 false_p、非 out_of_scope，则把 `active=True`；清除 `risk_accepted=False`；调用 `update_endpoint_statuses(finding, accept_risk=False)`；`perform_save` 为真时保存。
- L1011-1018 `post_comments` 为真时发 Jira 取消评论；若 Jira 配置为推送全部或保持同步则 `jira_services.push(finding)`。L1020-1028 若 `user` 非空添加 note“removed a risk exception from this finding”并追加 `describe_cause(reason=reason, source=source)`；后者（L1031-1040）把 `source` 渲染为 `via <source>`、`reason` 渲染为 `reason: <reason>`，用逗号连接并放在括号内，没有内容时返回空串。
- 辅助函数 `update_endpoint_statuses(finding, *, accept_risk)`（L1048-1059）遍历 `finding.status_finding.all()`（旧 Endpoint_Status）：`accept_risk=True` 时设 `active=False`、`mitigated=True`、`risk_accepted=True`，否则设 `active=True`、`mitigated=False`、`risk_accepted=False`，两者都更新 `last_modified` 并保存。它不直接操作 Location 引用状态；Location 状态如何随风险接受变化在未归档的 location 联动代码中，本文未核对。


## 8. 风险接受 API：序列化器、批量接受与动作

原文件 `dojo/risk_acceptance/api/serializer.py` L48-122：

```python
    def to_internal_value(self, data):
        # A new acceptance with no expiration_date in the request gets the configured window
        # (risk_acceptance_form_default_days, the same default the classic form and reinstate use),
        # so one created over the API does not silently live forever. Only an omitted key is
        # defaulted: an explicit null is how a caller asks for an acceptance that never expires.
        validated = super().to_internal_value(data)
        if self.instance is None and "expiration_date" not in validated and ra_helper.expiration_days() > 0:
            validated["expiration_date"] = ra_helper.default_expiration_date()
        return validated

    def create(self, validated_data):
        instance = super().create(validated_data)
        user = getattr(self.context.get("request", None), "user", None)
        ra_helper.add_findings_to_risk_acceptance(user, instance, instance.accepted_findings.all())

        # Add risk acceptance to engagement
        # This is fine as Pro has its own model + relationshop to track links with engagements.
        if instance.accepted_findings.exists():
            engagement = instance.accepted_findings.first().test.engagement
            engagement.risk_acceptance.add(instance)

        return instance

    def update(self, instance, validated_data):
        # Determine findings to risk accept, and findings to unaccept risk. A partial update
        # that does not send accepted_findings leaves the accepted findings as they are.
        findings_to_add = findings_to_remove = Finding.objects.none()
        if "accepted_findings" in validated_data:
            existing_findings = Finding.objects.filter(risk_acceptance=self.instance.id)
            new_findings_ids = [x.id for x in validated_data["accepted_findings"]]
            new_findings = Finding.objects.filter(id__in=new_findings_ids)
            findings_to_add = set(new_findings) - set(existing_findings)
            findings_to_remove = set(existing_findings) - set(new_findings)
            findings_to_add = Finding.objects.filter(id__in=[x.id for x in findings_to_add])
            findings_to_remove = Finding.objects.filter(id__in=[x.id for x in findings_to_remove])
        old_expiration_date = self.instance.expiration_date
        # Make the update in the database
        instance = super().update(instance, validated_data)
        user = getattr(self.context.get("request", None), "user", None)
        # Add the new findings
        ra_helper.add_findings_to_risk_acceptance(user, instance, findings_to_add)
        # Remove the ones that were not present in the payload
        for finding in findings_to_remove:
            ra_helper.remove_finding_from_risk_acceptance(user, instance, finding)

        if instance.expiration_date != old_expiration_date:
            ra_helper.reinstate(instance, old_expiration_date)

        # Handle orphaned risk acceptances: link to engagement if it now has findings
        # This is fine as Pro has its own model + relationshop to track links with engagements.
        if instance.accepted_findings.exists() and not instance.engagement:
            engagement = instance.accepted_findings.first().test.engagement
            engagement.risk_acceptance.add(instance)

        return instance

    def validate_findings_not_accepted_elsewhere(self, findings_ids):
        """
        Refuse a finding that is already risk accepted, through another acceptance or a simple risk acceptance.

        A finding belongs to one acceptance: removing it from one, or expiring one, clears the finding's
        single risk_accepted flag, so a second acceptance would be left holding an active finding. Keyed on
        the flag rather than on membership, so a finding an expired acceptance kept may be accepted again.
        Findings this acceptance already holds are not checked.
        """
        added_ids = set(findings_ids)
        if self.instance is not None:
            added_ids -= set(self.instance.accepted_findings.values_list("id", flat=True))
        held = Finding.objects.filter(id__in=added_ids, risk_accepted=True).order_by("id").values_list("id", "title")
        if messages := [
            _('Finding "%(title)s" (%(id)s) is already risk accepted. A finding can be in only one risk acceptance.')
            % {"title": title, "id": finding_id}
            for finding_id, title in held
        ]:
            raise serializers.ValidationError({"accepted_findings": messages})
```

- L48-56 `to_internal_value`：仅当 `self.instance is None`（创建）且请求数据中没有 `expiration_date` 且 `expiration_days() > 0` 时，填入 `default_expiration_date()`。注释强调只有“省略键”才套默认值，显式 `null` 表示永不过期；`expiration_days()` 为 0 时也不填，字段保持 None。
- L58-69 `create`：`super().create` 后以请求用户调用 `add_findings_to_risk_acceptance(user, instance, instance.accepted_findings.all())`；若存在成员，把第一个成员所属的 Engagement 通过 `engagement.risk_acceptance.add(instance)` 关联（注释说明 Pro 有自己的关联模型）。
- L71-102 `update`：若 payload 含 `accepted_findings`，分别计算相对现有成员的新增与移除集合；记录 `old_expiration_date`；`super().update` 后调用 helper 添加新增成员、移除被删成员；若 `expiration_date` 变化则调用 `reinstate(instance, old_expiration_date)`（未传 user 与 reason，按 helper L96-97 该路径不会生成风险接受 note；显式 API `reinstate` 动作会传 user/reason）；若 RA 此时有成员且原先无 Engagement，再补关联。
- L104-122 `validate_findings_not_accepted_elsewhere`：新增 id 集合先去重地排除本 RA 已持有的成员（编辑时）；查询其中 `risk_accepted=True` 的 Finding，按标题与 id 生成每条错误信息并挂在 `accepted_findings` 字段下抛出 `ValidationError`。文档串说明按 `risk_accepted` 标志而非成员关系判断，因此已到期 RA 保留的成员可以再次被接受，而一个 Finding 同一时间只能属于一个生效的风险接受。


原文件 `dojo/risk_acceptance/api/serializer.py` L153-195：

```python
    def validate(self, data):
        def validate_findings_have_same_engagement(finding_objects: list[Finding]):
            engagements = finding_objects.values_list("test__engagement__id", flat=True).distinct().count()
            if engagements > 1:
                msg = "You are not permitted to add findings from multiple engagements"
                raise PermissionDenied(msg)

        # Each finding once, in the order first named: a repeated id is the same finding, and left
        # in it makes the list longer than the authorized rows counted below, which read as a
        # finding the caller may not see.
        findings = list(dict.fromkeys(data.get("accepted_findings", [])))
        if "accepted_findings" in data:
            data["accepted_findings"] = findings
        findings_ids = [x.id for x in findings]
        finding_objects = Finding.objects.filter(id__in=findings_ids)
        authed_findings = get_authorized_findings("edit").filter(id__in=findings_ids)
        if len(findings) != len(authed_findings):
            msg = "You are not permitted to add one or more selected findings to this risk acceptance"
            raise PermissionDenied(msg)
        self.validate_findings_not_accepted_elsewhere(findings_ids)
        if self.context["request"].method == "POST":
            validate_findings_have_same_engagement(finding_objects)

            # Validate product allows full risk acceptance BEFORE creating instance
            if finding_objects.exists():
                engagement = finding_objects.first().test.engagement
                if not engagement.product.enable_full_risk_acceptance:
                    msg = "Full risk acceptance is not enabled for this product"
                    raise PermissionDenied(msg)
        elif self.context["request"].method in {"PATCH", "PUT"}:
            # Use the reverse relation instead of filtering
            existing_findings = self.instance.accepted_findings.all()
            existing_and_new_findings = existing_findings | finding_objects
            validate_findings_have_same_engagement(existing_and_new_findings)

            # Explicit check to prevent engagement switching
            risk_acceptance_engagement = self.instance.engagement
            if risk_acceptance_engagement and finding_objects.exists():
                new_findings_engagement = finding_objects.first().test.engagement
                if risk_acceptance_engagement.id != new_findings_engagement.id:
                    msg = f"Risk Acceptance belongs to engagement {risk_acceptance_engagement.id}. Cannot add findings from engagement {new_findings_engagement.id}"
                    raise ValidationError(msg)
        return data
```

- L163-166 用 `dict.fromkeys` 对 `accepted_findings` 去重并保持首次出现顺序后写回 `data`；注释说明重复 id 会让列表长度大于后续权限查询命中的行数，被误判为无权限。
- L167-171 取这些 id 的 Finding 与 `get_authorized_findings("edit").filter(id__in=...)` 比较数量，不一致即抛 `PermissionDenied`（存在无权编辑或不存在 id）。L172 调用 `validate_findings_not_accepted_elsewhere`。
- L173-181 POST：`validate_findings_have_same_engagement` 检查所有成员属于同一 Engagement（`distinct().count() > 1` 抛 `PermissionDenied`）；若存在成员，还要求该 Engagement 的 Product `enable_full_risk_acceptance` 为真，否则抛 `PermissionDenied("Full risk acceptance is not enabled for this product")`。
- L182-194 PATCH/PUT：把现有成员与本次提交成员合并后再校验同一 Engagement；另外显式检查：若 RA 已关联 Engagement 且本次提交了 Finding，则新 Finding 的 Engagement 必须与 RA 的 Engagement 相同，否则抛 `ValidationError`，防止通过更新切换归属 Engagement。注意此段校验中没有再次检查 `enable_full_risk_acceptance`，只有 POST 分支检查；更新时增删成员的开关约束是否存在其他层拦截，本文未归档确认。


原文件 `dojo/risk_acceptance/api/mixins.py` L20-49：

```python
# Stands for "the request did not name a date", which gets the default window, as distinct from an
# explicit null, which asks for an acceptance that never expires.
DEFAULT_EXPIRATION = object()


class AcceptedRisk(NamedTuple):
    vulnerability_id: str
    justification: str
    accepted_by: str
    expiration_date: object = DEFAULT_EXPIRATION


class AcceptedRiskSerializer(serializers.Serializer):
    vulnerability_id = serializers.CharField(
        max_length=50,
        label="Vulnerability Id",
        help_text="An id of a vulnerability in a security advisory associated with this finding. Can be a Common Vulnerabilities and Exposure (CVE) or from other sources.")
    justification = serializers.CharField(help_text="Justification for accepting findings with this vulnerability id")
    accepted_by = serializers.CharField(max_length=200, help_text="Name or email of person who accepts the risk")
    expiration_date = serializers.DateTimeField(
        required=False,
        allow_null=True,
        help_text=(
            "When the risk acceptance expires. Omit it to use the number of days in the Default Risk "
            "Acceptance Days system setting (none when that is 0); send null for one that never expires."
        ),
    )

    def create(self, validated_data):
        return AcceptedRisk(**validated_data)
```

- L20-22 `DEFAULT_EXPIRATION = object()` 是哨兵值，用来区分“请求未提供到期日”与“显式传 null”。
- L25-29 `AcceptedRisk` 为 NamedTuple：`vulnerability_id`、`justification`、`accepted_by`、`expiration_date`（默认哨兵）。
- L32-49 `AcceptedRiskSerializer`：`vulnerability_id` 最长 50；`justification`、`accepted_by` 最长 200；`expiration_date` 可选且 `allow_null=True`，帮助文案说明省略时用 Default Risk Acceptance Days 设置（设置为 0 时不过期），传 null 表示永不过期。`create` 返回 `AcceptedRisk(**validated_data)`。


原文件 `dojo/risk_acceptance/api/mixins.py` L108-136：

```python
def _expiration_date(risk: AcceptedRisk):
    """The date the caller asked for, or the default window when they named none (as the classic form does)."""
    if risk.expiration_date is not DEFAULT_EXPIRATION:
        return risk.expiration_date
    if ra_helper.expiration_days() > 0:
        return ra_helper.default_expiration_date()
    return None


def _accept_risks(accepted_risks: list[AcceptedRisk], base_findings: QuerySet, owner: User, engagement: Engagement | None = None):
    """
    Create one risk acceptance per vulnerability id that matches any of base_findings, and accept those findings.

    The findings get what every other way of accepting risk gives them (the note, the endpoint
    statuses, the save signals and the JIRA push and comment), through the batched
    ra_helper.accept_findings_in_bulk(). Each risk acceptance is linked to `engagement` first,
    so the note and the JIRA comment can link to its page.
    """
    accepted = []
    for risk in accepted_risks:
        # Resolve to concrete ids in two flat steps and update by primary key. Composing the
        # vulnerability subquery into base_findings and calling update() on that makes Django
        # emit "id IN (SELECT ... FROM dojo_finding ...)", a self-join four tables deep; when
        # the planner underestimates these tables (e.g. vacuumed but never analyzed) it runs
        # as nested sequential scans and a single UPDATE can take minutes.
        vulnerability_finding_ids = list(finding_ids_with_vulnerability_ids(risk.vulnerability_id, lookup="exact"))
        if not vulnerability_finding_ids:
            continue
        finding_ids = list(base_findings.filter(id__in=vulnerability_finding_ids).values_list("id", flat=True))
```

- L108-114 `_expiration_date(risk)`：若 `risk.expiration_date is not DEFAULT_EXPIRATION` 直接返回调用方给的值（可能是 None）；否则当 `expiration_days() > 0` 返回 `default_expiration_date()`，为 0 时返回 None。
- L117-136 `_accept_risks(accepted_risks, base_findings, owner, engagement=None)` 文档串说明：为每个能匹配到成员的 vulnerability id 创建一条风险接受并接受这些 Finding；成员得到的 note、端点状态、保存信号、Jira 推送/评论都通过批量 `accept_findings_in_bulk` 完成；每条 RA 先关联 Engagement，使 note 与 Jira 评论能链接到该 RA 页面。代码先按 `finding_ids_with_vulnerability_ids(risk.vulnerability_id, lookup="exact")` 取具体 id（注释解释避免 Django 生成四表自连接的 UPDATE），再与 `base_findings` 求交集；`finding_ids` 为空则跳过。
- L138-139 是两行关于用 vulnerability_id 命名风险接受的遗留注释（所以当前名字追加时间戳后缀），本次未摘录；L140-153 继续 `if finding_ids:` 块：名称由 `vulnerability_id + " via api at " + 当前时间（%b %d, %Y, %H:%M:%S）` 组成并截断到 100 字符；创建 `Risk_Acceptance`，owner 为提交用户、`decision=TREATMENT_ACCEPT`、`decision_details=justification`、`accepted_by` 截断 200 字符、`expiration_date=_expiration_date(risk)`；若传入 Engagement 则关联；`accepted_findings.set(finding_ids)` 后调用 `accept_findings_in_bulk(owner, acceptance, finding_ids)`，再 `acceptance.save()` 并收集。


两个 mixin 暴露的 `accept_risks` 动作：`AcceptedRisksMixin.accept_risks`（L52-80）挂在单个对象（如 Engagement/Test）下，权限为 `IsAuthenticated` 加 `UserHasRiskAcceptanceRelatedObjectPermission`，先取所属 Product 并要求 `enable_full_risk_acceptance`，再以该对象/Engagement 的 `unaccepted_open_findings` 为候选调用 `_accept_risks`，返回创建的 RA 列表与 201。`AcceptedFindingsMixin.accept_risks`（L83-105）是列表级动作，只声明 `IsAuthenticated`，自行遍历 `get_authorized_engagements("edit")`，跳过未开启完整风险接受的产品，对每个 Engagement 的 `unaccepted_open_findings` 逐个调用 `_accept_risks` 并合并结果返回 201。`unaccepted_open_findings` 定义在 `Finding` 上（`finding/models.py` L853-861）：`active=True, duplicate=False, risk_accepted=False`，并按 `enforce_verified_status` 或 `enforce_verified_status_metrics` 追加 `verified=True` 过滤。

原文件 `dojo/risk_acceptance/api/views.py` L128-191：

```python
    def expire(self, request, pk=None):
        """Expire a risk acceptance now, instead of waiting for its expiration date."""
        risk_acceptance = self.get_object()
        if risk_acceptance.expiration_date_handled:
            return Response(
                {"error": "This risk acceptance has already expired."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        request_serializer = RiskAcceptanceExpireSerializer(data=request.data)
        request_serializer.is_valid(raise_exception=True)

        ra_helper.expire_now(
            risk_acceptance,
            user=request.user,
            reason=request_serializer.validated_data.get("reason"),
        )

        risk_acceptance.refresh_from_db()
        return Response(self.get_serializer(risk_acceptance).data, status=status.HTTP_200_OK)

    @extend_schema(
        methods=["POST"],
        request=RiskAcceptanceReinstateSerializer,
        responses={
            status.HTTP_200_OK: RiskAcceptanceSerializer,
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(
                description="Returned if the risk acceptance has not expired",
            ),
        },
    )
    @action(detail=True, methods=["post"])
    def reinstate(self, request, pk=None):
        """
        Reinstate an expired risk acceptance, re-accepting the findings it covers.

        Send `expiration_date` to say how long for. Without one the risk acceptance is
        reinstated for the number of days in the Risk Acceptance Form Default Days setting.
        """
        risk_acceptance = self.get_object()
        if not risk_acceptance.expiration_date_handled:
            return Response(
                {"error": "This risk acceptance has not expired, so it cannot be reinstated."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        request_serializer = RiskAcceptanceReinstateSerializer(data=request.data)
        request_serializer.is_valid(raise_exception=True)

        # reinstate() keeps a requested date that differs from the one already stored, which is
        # how the edit form and the serializer hand it a new date too.
        old_expiration_date = risk_acceptance.expiration_date
        if requested_expiration_date := request_serializer.validated_data.get("expiration_date"):
            risk_acceptance.expiration_date = requested_expiration_date

        ra_helper.reinstate(
            risk_acceptance,
            old_expiration_date,
            user=request.user,
            reason=request_serializer.validated_data.get("reason"),
        )

        risk_acceptance.refresh_from_db()
        return Response(self.get_serializer(risk_acceptance).data, status=status.HTTP_200_OK)
```

- L128-147 `expire` 动作：取对象；若 `expiration_date_handled` 已非空返回 400 与错误文本“This risk acceptance has already expired.”；用 `RiskAcceptanceExpireSerializer` 校验可选 `reason`（最长 2000，可空白）；调用 `ra_helper.expire_now(risk_acceptance, user=request.user, reason=...)`（未传 run，因此内部会即时发通知）；`refresh_from_db()` 后返回序列化的 RA 与 200。
- L160-191 `reinstate` 动作：若 `expiration_date_handled` 为空返回 400“This risk acceptance has not expired, so it cannot be reinstated.”；用 `RiskAcceptanceReinstateSerializer` 校验可选 `expiration_date`（可空）与 `reason`；记录 `old_expiration_date`，若请求提供了非空的 `expiration_date` 则写到实例；调用 `ra_helper.reinstate(risk_acceptance, old_expiration_date, user=request.user, reason=...)`；刷新后返回 200。因为传了 user 与 reason，该路径会在 RA 上留下恢复 note；未提供日期时 helper 按默认天数重新计算。


`download_proof` 动作（L200-226，未摘录）：无证明文件时返回 404；通过 `file_object.storage.open(..., "rb")` 打开存储后端而不是拼 `MEDIA_ROOT` 路径，返回 `FileResponse` 并在 `_resource_closers` 注册关闭句柄，响应头带 `Content-Length` 与 `Content-Disposition: attachment; filename=...`。

## 9. 重导入重新激活 Finding 与 SLA 重启

原文件 `dojo/importers/default_reimporter.py` L1313-1345：

```python
        existing_finding.mitigated = None
        existing_finding.is_mitigated = False
        existing_finding.mitigated_by = None
        # A duplicate finding must stay inactive/unverified (see set_duplicate and the
        # "Duplicate findings cannot be verified or active" form validation). Un-mitigate it
        # but do not reactivate it, otherwise we create an invalid active/verified duplicate state.
        if existing_finding.duplicate:
            existing_finding.active = False
            existing_finding.verified = False
        else:
            existing_finding.active = True
            if self.verified is not None:
                existing_finding.verified = self.verified

        component_name = getattr(unsaved_finding, "component_name", None)
        component_version = getattr(unsaved_finding, "component_version", None)
        existing_finding.component_name = existing_finding.component_name or component_name
        existing_finding.component_version = existing_finding.component_version or component_version
        if existing_finding.get_sla_configuration().restart_sla_on_reactivation:
            # restart the sla start date to the current date, finding.save() will set new sla_expiration_date
            existing_finding.sla_start_date = self.now
        existing_finding = self.process_cve(existing_finding)
        if existing_finding.get_sla_configuration().restart_sla_on_reactivation:
            # restart the sla start date to the current date, finding.save() will set new sla_expiration_date
            existing_finding.sla_start_date = self.now
        # don't dedupe before endpoints/locations are added, postprocessing will be done on next save (in calling method)
        if not self.save_matched_finding(existing_finding, no_options=True):
            return existing_finding, True

        if existing_finding.duplicate:
            note_entry = f"Un-mitigated by {self.scan_type} re-upload but kept inactive because the finding is a duplicate."
        else:
            note_entry = f"Re-activated by {self.scan_type} re-upload."
```

- L1313-1315 重新激活时清空缓解信息：`mitigated=None`、`is_mitigated=False`、`mitigated_by=None`。
- L1316-1325 若 `existing_finding.duplicate` 为真：保持 `active=False`、`verified=False`（注释说明重复件必须保持 inactive/unverified，否则会产生“重复件不能 active/verified”的非法状态），只解除缓解；否则设 `active=True`，且仅当 `self.verified` 不为 None 时把 `verified` 设为导入结果的值（None 表示保留原值）。
- L1327-1330 只有当现有 `component_name`/`component_version` 为空时才用本次导入的对应值补上（`existing or new` 语义）。
- L1331-1337 读取 `existing_finding.get_sla_configuration().restart_sla_on_reactivation`；为真时把 `sla_start_date` 设为 `self.now`，并在调用 `self.process_cve(existing_finding)` 前后各赋值一次（同一值，注释均写“restart the sla start date to the current date, finding.save() will set new sla_expiration_date”）；源码未说明为何需要两次赋值。`self.now` 的类型与生成方式在未归档的导入器基类中，本文未核对。
- L1338-1340 `save_matched_finding(existing_finding, no_options=True)` 返回假时返回 `(existing_finding, True)` 让循环继续处理下一条；L1342-1352 否则按是否 duplicate 选择 note 文本（duplicate 为“Un-mitigated ... but kept inactive because the finding is a duplicate.”，非 duplicate 为“Re-activated by <scan_type> re-upload.”），记录位置重激活、排队写 note、加入 `reactivated_items`，最后返回 `(existing_finding, False)` 以继续后续处理。


## 10. 文档对照、版本差异与未覆盖范围

- `OS__sla_configuration.md` 的 frontmatter 标注 `audience: opensource`，但正文混入大量 Pro 内容：L12 提到按 Finding Risk 设置（标注 Pro），L41 标题“Managing SLA Configurations (Pro)”，L43-47 描述 Pro 的 Configuration 菜单与配置权限，L51 写“按 Severity 或 Risk”，L59 写可选 Service Level configuration Type 的 Severity/Risk，L65 标题“Apply an SLA Configuration to an Asset (Pro)”。OS 3.6.100 的 `SLA_Configuration` 只有 Critical/High/Medium/Low 四级天数与 enforce 开关，没有 Risk、Info 或类型字段；这些 Pro 段落不适用于 OS 代码。
- `OS__sla_configuration.md` L16 称 SLA 从“Finding 在 DefectDojo 创建的日期”开始倒计时；源码 `get_sla_start_date()` 用的是 `sla_start_date`（风险接受到期重启或重导入重激活时写入）否则 Finding 的 `date` 字段。`date` 是“发现漏洞的日期”，导入器可能由报告提供，并不保证等于入库创建时间。L57 的 Restart SLA on Finding Reactivation 对应 `restart_sla_on_reactivation`，重导入侧写入点见 `default_reimporter.py` L1331-1337；L79 的风险接受 Restart SLA Expired 对应 `restart_sla_expired`，写入点见 `_expire_now` L176-177；L81 称这两类是重置 SLA 的仅有机会（不改资产配置时），与已归档代码中的写入点一致。
- `OS__sla_configuration.md` L63 称天数范围为 0 到 36500，0 表示 SLA 开始当天到期；与 `SLA_DAYS_MAX = 36500`、`MinValueValidator(0)`、`MaxValueValidator(SLA_DAYS_MAX)` 及 `_set_sla_expiration_date()` 的 `relativedelta(days=0)` 行为一致。
- `Finding.sla_expiration_date` 的模型帮助文案（`finding/models.py` L121）称该字段为空时回退到 `date`；但 `_set_sla_expiration_date()` 只在 `sla_period` 非空且 enforce 为真时计算，否则把 `sla_expiration_date` 置 None；`violates_sla` 在到期日为空时返回 None（假），`sla_days_remaining()` 返回 None。因此帮助文案描述的回退行为在已归档代码中不存在。
- `SLA_Configuration.save()` L374-376 的注释引用“line 1058”，与实际文件行号不符，是迁移残留；`sla_config/helpers.py` L46-47 的注释与 L47 实际调用公开方法 `set_sla_expiration_date()` 存在出入，且 L27-28 的提前返回早于 L51-56 的 `async_updating` 复位（可能留下未复位标志，未实测）。
- `OS__risk_acceptance.md` L13 称 OS 的风险接受“不是独立对象，只与 Engagement 关联，只能包含所在 Engagement 的 Findings”；数据库模型 `Risk_Acceptance` 实际有自己的表与主键，`engagement` 只是通过 `Engagement.risk_acceptance` 多对多反向关系取的属性且可为 None（`helper.py` L43-78 明确把“无 Engagement 也无成员”之外的“无 Engagement 但有成员”视为受支持状态，`_accept_risks` 与 SonarQube 同步路径不建立该关联）。API 序列化器在 POST/PATCH/PUT 中强制单 Engagement 约束，所以文档描述更接近对外行为与 UI 约定，而非模型层事实。
- `OS__risk_acceptance.md` L49/L51 称默认有效期取 System Settings 的 Risk Acceptance Form Default Days（空或 180；0 表示不过期），显式 `expiration_date: null` 表示永不过期；与 `helper.py` L23-40、`serializer.py` L48-56、`mixins.py` L108-114 一致。L63 同一 Finding 只能属于一个生效风险接受、已被到期 RA 保留的 Finding 可再次接受，对应 `validate_findings_not_accepted_elsewhere`（按 `risk_accepted` 标志判断）；L83 删除 RA 后因其他原因关闭的 Finding 与从未被接受的重复件保持原状态，对应 `release_finding`/`not_held`；L116-132 编辑到期日触发恢复及移除规则，对应 `serializer.py` L93-94 与 `_reinstate` 的两个移除函数；L136 称“已过期”精确定义为 `expiration_date_handled` 非空，与 `Risk_Acceptance.is_expired` 一致。
- `OS__risk_acceptance.md` L140-141 称 `POST .../expire/` 已过期返回 400、`POST .../reinstate/` 未过期返回 400，且两者接受可选 `reason` 记录为 RA note 并记录操作者；`views.py` L128-191 与 `expire_now`/`reinstate` 已核对一致（显式动作会传 user/reason）。文档 L118-123 称恢复时会给关联 Jira issue 发评论；代码在 `_reinstate` L299-301 通过 `transaction.on_commit` 安排 `post_jira_comments`。
- `settings.dist.py` L1148-1154 的 `risk_acceptance_expiration_handler` beat 计划为 `crontab(minute=0, hour="*/3")`（每 3 小时整点运行），同行注释却写“every 72 minutes”；两者不一致，应以 cron 表达式为准，且是否另有手动触发/任务队列节流不在本篇验证范围。L1141-1146 的 `compute-sla-age-and-notify` 计划为每日 07:30，其任务实现未归档。
- 未覆盖与未验证：未安装或启动 DefectDojo/Django/PostgreSQL/Redis/Celery，未执行任何模型保存、Celery 任务、定时任务、API 请求或表单提交；异步重算中 `async_updating` 锁的实际行为、提前 return 是否真会留下标志、`mass_model_updater` 与 `System_Settings.objects.get()` 是否缓存、Jira/通知发送、邮件投递、`self.now` 的具体类型与取值、Location 状态在风险接受中的联动（未归档位置联动代码）均未实测或未核对。`SLA_Configuration` 仅在与产品切换/保存交互方面见主文第 8 节与注释 01，本篇未重摘 `Product.save()`；`Risk_Acceptance.copy()`、`accept_findings_in_bulk()`、`download_proof` 的响应细节与 `new_sla_config` 等只按行号概述，未逐段摘录。

## 复验方法与未覆盖说明

1. 在专题根目录核对 [`../上游原文/SHA256SUMS.txt`](../上游原文/SHA256SUMS.txt)，或在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`，确认 `django-DefectDojo-3.6.100/` 下原文与清单一致；本文件引用的原文路径均在清单中。
2. 需要对照上游仓库时，使用固定提交 `9a5e0793c1e15dd7c63803842abbdbe8ab035c76` 检出 `DefectDojo/django-DefectDojo`，按相同相对路径与行号比较；代码块中的行号区间可直接在对应文件中定位。本文件是节选，未列出的行段（导入、getter、未引用的分支等）未逐行注释。
3. 所有运行时行为、数据库锁与触发器效果、Celery 调度与通知送达均未在运行环境验证；本注释的“未覆盖”仅指本篇未逐行展开，完整清单见主文第 13 节与来源说明的已知缺口。
4. 本文件对 `risk_acceptance/helper.py` 的 `accept_findings_in_bulk`、`findings_accepted_elsewhere`、`findings_closed_since_expiry`、`update_endpoint_statuses` 与 `mixins.py` 的 `accept_risks` 动作、`views.py` 的 `download_proof` 只按行号与文档串概述，未逐段贴出；SLA 配置列表/新建视图未摘录。
5. Product 切换 SLA 配置的保存逻辑与异步调度锁见主文第 8 节与注释 01，本篇未摘录 `dojo/product/models.py`；`SLAConfigForm`、位置状态联动、Celery 通知任务与导入器基类不在已归档 49 个文件中。
