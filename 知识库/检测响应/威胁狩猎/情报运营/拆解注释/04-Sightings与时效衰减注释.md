# 注释 04：Sightings、外部 SightingDB 与时效衰减

本注释静态阅读 MISP 2.5.56 的观测记录（`Sighting`）、外部观测库查询（`Sightingdb`）与时效衰减模型（`DecayingModel` 及其公式类），逐段说明“谁在何时看到/否定了某个 IOC”“过期声明如何删除旧记录”“衰减分数如何由标签数值、最近一次观测时间和公式计算”。

固定上游：

- `MISP/MISP`，标签 `v2.5.56`，提交 `e00656f43c0f4f7cf4c38911bf3ecb4766c4a911`，许可 AGPL-3.0，取得日期 2026-12-21。

原文件（路径相对仓库根，原文在 [`../上游原文/MISP-2.5.56/`](../上游原文/MISP-2.5.56/LICENSE) 下同名位置）：

- `app/Model/Sighting.php`
- `app/Model/Sightingdb.php`
- `app/Model/DecayingModel.php`
- `app/Model/DecayingModelMapping.php`
- `app/Model/DecayingModelsFormulas/Base.php`
- `app/Model/DecayingModelsFormulas/Polynomial.php`
- `app/Model/DecayingModelsFormulas/PolynomialExtended.php`
- `app/Model/DecayingModelsFormulas/Sightings.php`

对应主文章节：第 9 章（Sightings 与时效衰减）及第 12 章（配置、审计与后台任务）。

说明：代码块为上游原文节选，未改动代码字符；中文说明写在代码块后的条目里。行号均指固定提交中的原文件行号。静态阅读，未安装、启动或执行 MISP、PHP、数据库、Redis，未创建任何 sighting、未运行衰减计算或同步。

---

Sighting 表（`sightings`：`id, attribute_id, event_id, org_id, date_sighting, uuid, source, type`）记录某个组织对某个属性的观测反馈，`type` 在模型中固定为 0（`sighting`）、1（`false-positive`）、2（`expiration`）三种。衰减模型是一套可配置的评分函数：标签数值给出基础分，最近一次观测（没有观测时退回 `last_seen` 或属性更新时间）决定经过时间，公式再按模型参数计算当前分并与阈值比较。

## 1. Sighting 类型、保存校验与不可变假设

原文件 `app/Model/Sighting.php` L60-64：

```php
    const TYPE = array(
        0 => 'sighting',
        1 => 'false-positive',
        2 => 'expiration'
    );
```

- 模型常量 `TYPE` 把 0/1/2 映射为 `sighting`、`false-positive`、`expiration`；`saveSightings()` 会拒绝不在 `[0, 1, 2]` 的 `$type`（见下），但这些字符串名称只用于展示，不写入数据库。

原文件 `app/Model/Sighting.php` L73-94：

```php
    public function beforeValidate($options = array())
    {
        if (empty($this->data['Sighting']['id']) && empty($this->data['Sighting']['date_sighting'])) {
            $this->data['Sighting']['date_sighting'] = date('Y-m-d H:i:s');
        }
        if (empty($this->data['Sighting']['uuid'])) {
            $this->data['Sighting']['uuid'] = CakeText::uuid();
        } else {
            $this->data['Sighting']['uuid'] = strtolower($this->data['Sighting']['uuid']);
        }
        if ($this->__blockedOrgs === null) {
            $SightingBlocklist = ClassRegistry::init('SightingBlocklist');
            $this->__blockedOrgs = $SightingBlocklist->find('column', [
                'recursive' => -1,
                'fields' => ['org_uuid']
            ]);
        }
        if (!empty($this->data['Sighting']['org_uuid']) && in_array($this->data['Sighting']['org_uuid'], $this->__blockedOrgs)) {
            return false;
        }
        return true;
    }
```

- `beforeValidate()` 在新建且未提供 `date_sighting` 时填入当前时间 `date('Y-m-d H:i:s')`；UUID 未提供时生成并统一小写。
- 首次校验时加载 `SightingBlocklist` 中所有 `org_uuid` 到 `$__blockedOrgs`；若待保存记录的 `org_uuid` 在黑名单内，直接返回 `false` 拒绝保存。注意字段是 `org_uuid`，而 `sightings` 实际存储的是 `org_id`；只有当调用方传入 `org_uuid`（如同步导入数据）时这项检查才生效。
- `afterSave()`（L96-124）在发布开关或 workflow 触发时，读取完整 sighting 并调用 ZMQ 的 `sighting_save()`、Kafka 发布或 `sighting-after-save` workflow；发布的是单条 sighting 对象（带 `action` 字段），不是整个事件。

原文件 `app/Model/Sighting.php` L150-206：

```php
    public function captureSightings(array $sightings, $attributeId, $eventId, array $user)
    {
        // Since sightings are immutable (it is not possible to change it from web interface), we can check
        // if sighting with given uuid already exists and skip them
        $existingSighting = $this->existing($sightings);

        // Fetch existing organisations in bulk
        $existingOrganisations = $this->existingOrganisations($sightings);

        if ($attributeId === null) {
            // If attribute ID is not set, check real ID and also check if user can access that attribute
            $attributes = $this->Attribute->fetchAttributesSimple($user, [
                'conditions' => [
                    'Attribute.uuid' => array_column($sightings, 'attribute_uuid'),
                    'Attribute.event_id' => $eventId,
                ],
                'fields' => ['Attribute.id', 'Attribute.uuid'],
            ]);
            $attributes = array_column(array_column($attributes, 'Attribute'), 'id', 'uuid');
        }

        $toSave = [];
        foreach ($sightings as $sighting) {
            if (!empty($sighting['uuid']) && isset($existingSighting[$sighting['uuid']])) {
                continue; // already exists, skip
            }

            if ($attributeId === null) {
                if (isset($attributes[$sighting['attribute_uuid']])) {
                    $sighting['attribute_id'] = $attributes[$sighting['attribute_uuid']];
                } else {
                    continue; // attribute not exists ar user don't have permission to access it
                }
            } else {
                $sighting['attribute_id'] = $attributeId;
            }

            $orgId = 0;
            // Only sync users and site admins record sightings on behalf of other organisations
            if (isset($sighting['Organisation']) && (!empty($user['Role']['perm_sync']) || !empty($user['Role']['perm_site_admin']))) {
                if (isset($existingOrganisations[$sighting['Organisation']['uuid']])) {
                    $orgId = $existingOrganisations[$sighting['Organisation']['uuid']];
                } else {
                    $orgId = $this->Organisation->captureOrg($sighting['Organisation'], $user);
                }
            } else if (isset($user['org_id'])) {
                $orgId = $user['org_id'];
            }
            unset($sighting['id'], $sighting[$this->alias]);

            $sighting['org_id'] = $orgId;
            $sighting['event_id'] = $eventId;
            $toSave[] = $sighting;
        }

        return $this->saveMany($toSave);
    }
```

- `captureSightings($sightings, $attributeId, $eventId, $user)` 假设 sighting 不可变：先 `existing($sightings)` 找出已存在的 UUID，遇到同 UUID 直接跳过；`existingOrganisations()` 批量查已有组织 id。
- 当 `$attributeId === null`（按 UUID 导入）时，先用 `fetchAttributesSimple($user, ...)` 按属性 UUID 与 `event_id` 查属性，查不到（不存在或无权访问）的记录在循环里被跳过；这使导入方提交的 sighting 不会附到不可见属性上。
- 组织归属：只有 `perm_sync` 或 `perm_site_admin` 用户才能在数据带 `Organisation` 时代表其它组织记录（`captureOrg()` 或复用已有组织 id）；否则 `org_id` 取当前用户 `org_id`（若 `$user['org_id']` 未设置则保持 0）。
- 逐条去掉 `id` 与模型别名后写入 `org_id`、`event_id`、`attribute_id`，最后 `saveMany()`。注意这里没有再次校验 `type`，`type` 合法性由 `beforeValidate` 或调用方负责（已归档代码未见 `validate` 数组中对 `type` 的显式规则，读取者需注意）。

## 2. 通过 API 批量写入 Sighting：`saveSightings()`

原文件 `app/Model/Sighting.php` L880-897：

```php
    public function saveSightings($id, $values, $timestamp, $user, $type = false, $source = false, $sighting_uuid = false, $publish = false, $saveOnBehalfOf = false, $filters=[])
    {
        if (!in_array($type, array(0, 1, 2))) {
            return 'Invalid type, please change it before you POST 1000000 sightings.';
        }

        if ($sighting_uuid) {
            // Since sightings are immutable (it is not possible to change it from web interface), we can check
            // if sighting with given uuid already exists and quit early
            $existing_sighting = $this->find('count', array(
                'recursive' => -1,
                'conditions' => array('uuid' => $sighting_uuid),
                'callbacks' => false,
            ));
            if ($existing_sighting) {
                return 0;
            }
        }
```

- `saveSightings($id, $values, $timestamp, $user, $type = false, $source = false, $sighting_uuid = false, $publish = false, $saveOnBehalfOf = false, $filters = [])` 首先要求 `$type` 严格属于 `[0, 1, 2]`，否则返回字符串 `'Invalid type, please change it before you POST 1000000 sightings.'`（原文如此）。
- 若提供 `sighting_uuid`，先 `find('count', ['uuid' => $sighting_uuid])`；已存在直接返回 `0`，实现幂等去重。注意只比较 UUID，不比较 event/attribute/org。

原文件 `app/Model/Sighting.php` L943-975：

```php
        $sightingsAdded = 0;
        foreach ($attributes as $attribute) {
            if ($type === '2') {
                // remove existing expiration by the same org if it exists
                $this->deleteAll(array(
                    'Sighting.org_id' => $user['org_id'],
                    'Sighting.type' => $type,
                    'Sighting.attribute_id' => $attribute['Attribute']['id'],
                ));
            }
            $this->create();
            $sighting = array(
                'attribute_id' => $attribute['Attribute']['id'],
                'event_id' => $attribute['Attribute']['event_id'],
                'org_id' => ($saveOnBehalfOf === false) ? $user['org_id'] : $saveOnBehalfOf,
                'date_sighting' => $timestamp,
                'type' => $type,
                'source' => $source,
            );
            // zeroq: allow setting a specific uuid
            if ($sighting_uuid) {
                $sighting['uuid'] = $sighting_uuid;
            }
            $result = $this->save($sighting);
            if ($result === false) {
                return json_encode($this->validationErrors);
            }
            ++$sightingsAdded;
            if ($publish) {
                $this->Event->publishSightingsRouter($sighting['event_id'],  $user);
            }
        }
        return $sightingsAdded;
```

- 先用 `$id`（属性 id 或 UUID，或 `'stix'` 走值匹配）或 `$values`（按 `value1`/`value2` 等值匹配）拼条件，再经 `fetchAttributesSimple()`（无过滤时）或 `Attribute->restSearch()`（带 `$filters` 时）取属性；取不到任何属性时返回 `'No valid attributes found that match the criteria.'`。
- 循环中，当 `$type === '2'`（字符串或整数比较，PHP 松散比较下 `'2'` 与 `2` 成立）时，先删除同一组织、同一类型、同一属性上的既有 expiration：`deleteAll(['Sighting.org_id' => $user['org_id'], 'Sighting.type' => $type, 'Sighting.attribute_id' => $attribute['Attribute']['id']])`。因此 expiration 是“每组织每属性只保留最新一条”的覆盖语义，与注释中“sighting 不可变”并不完全一致。
- 每条记录写入 `attribute_id`、`event_id`、`org_id`（`$saveOnBehalfOf === false` 时取 `$user['org_id']`，否则取传入值）、`date_sighting`、`type`、`source`，可按需带 UUID；保存失败返回校验错误 JSON，成功则计数。`$publish` 为真时调用 `Event->publishSightingsRouter($sighting['event_id'], $user)`。

原文件 `app/Model/Sighting.php` L1439-1470：

```php
    public function pushSightings(array $user, ServerSyncTool $serverSync)
    {
        $server = $serverSync->server();

        if (!$serverSync->server()['Server']['push_sightings']) {
            return [];
        }
        $this->Server = ClassRegistry::init('Server');

        try {
            $eventArray = $this->Server->getEventIndexFromServer($serverSync);
        } catch (Exception $e) {
            $this->logException("Could not fetch event IDs from server {$server['Server']['name']}", $e);
            return [];
        }

        // Fetch local events that has sightings
        $localEvents = $this->Event->find('list', [
            'fields' => ['Event.uuid', 'Event.sighting_timestamp'],
            'conditions' => [
                'Event.uuid' => array_column($eventArray, 'uuid'),
                'Event.sighting_timestamp >' => 0,
            ],
        ]);

        // Filter just local events that has sighting_timestamp newer than remote event
        $eventUuids = [];
        foreach ($eventArray as $event) {
            if (isset($localEvents[$event['uuid']]) && $localEvents[$event['uuid']] > $event['sighting_timestamp']) {
                $eventUuids[] = $event['uuid'];
            }
        }
```

- `pushSightings($user, ServerSyncTool $serverSync)` 首先要求目标服务器的 `push_sightings` 为真，否则返回空数组。随后从远端拉事件索引（`Server->getEventIndexFromServer()`），取其中带 `sighting_timestamp` 的记录。
- 本地只保留 `Event.uuid` 在远端列表内且 `Event.sighting_timestamp > 0` 的事件，再比较“本地 `sighting_timestamp` > 远端该事件的 `sighting_timestamp`”，把满足的事件 UUID 加入待推送集合。也就是说推送按事件级 `sighting_timestamp` 增量，不是逐条 sighting 比较。
- 后续循环会逐事件取 `fetchEvent($user, ['event_uuid' => ..., 'metadata' => true])` 并调用推送（L1483 起），结合 `ServerSyncTool::filterSightingUuidsForPush()`/`uploadSightings()`（注释 05 的工具类字段）完成。节选在循环开始处结束，具体请求构造与失败处理未在此展开。

## 3. 外部 SightingDB 查询

原文件 `app/Model/Sightingdb.php` L228-286：

```php
    public function queryValues($values, $sightingdb)
    {
        $host = $sightingdb['Sightingdb']['host'];
        $port = $sightingdb['Sightingdb']['port'];
        App::uses('SyncTool', 'Tools');
        $syncTool = new SyncTool();
        $params = array(
            'ssl_verify_peer' => empty($sightingdb['Sightingdb']['ssl_skip_verification']),
            'ssl_verify_peer_name' => empty($sightingdb['Sightingdb']['ssl_skip_verification']),
            'ssl_verify_host' => empty($sightingdb['Sightingdb']['ssl_skip_verification']),
            'skip_proxy' => !empty($sightingdb['Sightingdb']['skip_proxy'])
        );
        $HttpSocket = $syncTool->createHttpSocket($params);
        $payload = array('items' => array());
        $namespace = empty($sightingdb['Sightingdb']['namespace']) ? 'all' : $sightingdb['Sightingdb']['namespace'];
        $valueLookup = array();
        foreach ($values as $k => $value) {
            $hashedValue = hash('sha256', $k);
            $payload['items'][] = array(
                'namespace' => $namespace,
                'value' => $hashedValue
            );
            $valueLookup[$hashedValue] = $k;
        }
        $request = array(
            'header' => array(
                'Accept' => 'application/json',
                'Content-Type' => 'application/json'
            )
        );
        try {
            $response = $HttpSocket->post(
                sprintf(
                    '%s:%s/rb',
                    $host,
                    $port
                ),
                json_encode($payload),
                $request
            );
        } catch (Exception $e) {
            return $values;
        }
        if ($response->code == 200) {
            $responseData = json_decode($response->body, true);
            if ($responseData !== false && empty($responseData['error'])) {
                foreach ($responseData['items'] as $k => $item) {
                    if (empty($item['error'])) {
                        $values[$valueLookup[$item['value']]][$sightingdb['Sightingdb']['id']] = array(
                            'first_seen' => $item['first_seen'],
                            'last_seen' => $item['last_seen'],
                            'count' => $item['count'],
                            'sightingdb_id' => $sightingdb['Sightingdb']['id']
                        );
                    }
                }
            }
        }
        return $values;
```

- `queryValues($values, $sightingdb)` 通过 `SyncTool::createHttpSocket()` 创建 HTTP 客户端，按 `ssl_skip_verification` 决定是否校验证书/主机名，`skip_proxy` 决定是否跳过代理。
- 载荷 `items` 中每个待查值以 `hash('sha256', $key)` 作为 `value`，命名空间取 `sightingdb.namespace`，为空时为 `'all'`；用 `valueLookup` 映射回原始 key，避免把明文值发给外部 SightingDB。
- 向 `sprintf('%s:%s/rb', host, port)` 发送 JSON POST（`Accept`/`Content-Type` 均为 `application/json`）。HTTP 状态 200 且响应无 `error` 时，对每个 item 读取 `first_seen`、`last_seen`、`count`，写回 `$values[$原始key][$sightingdb['Sightingdb']['id']]`；请求异常或非 200 时原样返回 `$values`。注意 `valueLookup` 用 sha256 作键，两个不同 key 恰好哈希相同时会互相覆盖（理论上极低概率）。
- `sightingdbs` 表字段为 `id, name, description, owner, host, port, timestamp, enabled, skip_proxy, ssl_skip_verification, namespace`；本函数不含鉴权参数，若部署需要 API key 需前置代理或额外扩展，不在已归档代码中。

## 4. 衰减模型的保存与默认值

原文件 `app/Model/DecayingModel.php` L57-105：

```php
    public function beforeValidate($options = array()) {
        parent::beforeValidate();

        if (!isset($this->data['DecayingModel']['name'])) { // Model must have a name
            return false;
        }
        if (!isset($this->data['DecayingModel']['all_orgs'])) { // visible to all orgs by default
            $this->data['DecayingModel']['all_orgs'] = 1;
        }

        if (!isset($this->data['DecayingModel']['formula'])) { // default to polynomial
            $this->data['DecayingModel']['formula'] = 'polynomial';
        }

        if ($this->data['DecayingModel']['formula'] == 'polynomial') {
            if (isset($this->data['DecayingModel']['parameters']['settings'])) { // polynomial doesn't have custom settings
                $this->data['DecayingModel']['parameters']['settings'] = '{}';
            }
        } else if (
            isset($this->data['DecayingModel']['parameters']['settings']) &&
            $this->data['DecayingModel']['parameters']['settings'] == ''
        ) {
            $this->data['DecayingModel']['parameters']['settings'] = '{}';
        }

        if (!empty($this->data['DecayingModel']['attribute_types']) && !is_array($this->data['DecayingModel']['attribute_types'])) {
            $encoded = json_decode($this->data['DecayingModel']['attribute_types'], true);
            if ($encoded === null) {
                return false;
            }
        }

        if (!isset($this->data['DecayingModel']['parameters'])) {
            $this->data['DecayingModel']['parameters'] = array('threshold' => 0, 'lifetime' => 0, 'decay_speed' => 0);
        }
        if (
            !empty($this->data['DecayingModel']['parameters']) &&
            !is_array($this->data['DecayingModel']['parameters'])
        ) {
            $encoded = json_decode($this->data['DecayingModel']['parameters'], true);
            if ($encoded === null) {
                return false;
            }
            $encoded = $this->__adjustParameters($encoded);
            $this->data['DecayingModel']['parameters'] = json_encode($encoded);
        } else {
            $this->data['DecayingModel']['parameters'] = $this->__adjustParameters($this->data['DecayingModel']['parameters']);
        }
        return true;
```

- `beforeValidate()` 要求模型必须有 `name`；`all_orgs` 缺省 1（所有组织可见），`formula` 缺省 `'polynomial'`。
- 多项式公式不保存自定义 `settings`：`formula == 'polynomial'` 时若传入 `parameters.settings` 会被覆盖为 `'{}'`；其它公式在 `settings == ''` 时也置 `'{}'`。
- `attribute_types` 可为数组或 JSON 字符串；若传字符串则 `json_decode`，解析失败返回 `false` 拒绝保存。`parameters` 缺失时默认 `['threshold' => 0, 'lifetime' => 0, 'decay_speed' => 0]`；字符串参数先解码，再经 `__adjustParameters()` 递归处理：数值字段四舍五入到 4 位小数，空值置 0，非数值字符串原样保留。
- `beforeSave()` 把 `parameters`（含其中的 `base_score_config`、`settings`）、`attribute_types`、`ref` 等数组字段 `json_encode`；`org_id` 缺省为 `MISP.host_org_id`。`decaying_models` 表字段为 `id, uuid, name, parameters, attribute_types, description, org_id, enabled, all_orgs, ref, formula, version, default`；`decaying_model_mappings` 表把 `attribute_type` 映射到 `model_id`。

## 5. 公式基类：基础分、最近观测与事件分

原文件 `app/Model/DecayingModelsFormulas/Base.php` L43-63：

```php
    protected function __getRatioScore($model, $tags)
    {
        $ratioScore = array();
        $taxonomy_base_ratio = $model['DecayingModel']['parameters']['base_score_config'];
        if (empty($taxonomy_base_ratio)) {
            return array();
        }
        $total_score = 0.0;
        foreach ($tags as $tag) {
            $tagBaseName = $this->__extractTagBasename($tag['Tag']['name'])['base'];
            if (isset($taxonomy_base_ratio[$tagBaseName]) && is_numeric($tag['Tag']['numerical_value'])) {
                $total_score += floatval($taxonomy_base_ratio[$tagBaseName]);
            }
        }
        foreach ($tags as $i => $tag) {
            $tagBaseName = $this->__extractTagBasename($tag['Tag']['name'])['base'];
            if (isset($taxonomy_base_ratio[$tagBaseName]) && is_numeric($tag['Tag']['numerical_value'])) {
                $ratioScore[$tagBaseName] = floatval($taxonomy_base_ratio[$tagBaseName]) / $total_score;
            }
        }
        return $ratioScore;
```

- `__getRatioScore($model, $tags)` 读取模型参数 `base_score_config`（分类基分权重）；为空直接返回空数组。它先对“标签名的基础段”在权重表中存在且 `numerical_value` 为数值的标签求和，再算每个标签基础段的占比（`权重 / 总和`）。因此基础分是“配置权重 × 标签数值”的加权和，而不是直接把标签数值相加。
- 标签名先经 `__extractTagBasename()` 拆成 `complete/namespace/predicate/2tag/base` 等段；只有带 `namespace:predicate` 形式的标签才有基础段，普通标签的 `base` 就是标签名本身。

原文件 `app/Model/DecayingModelsFormulas/Base.php` L67-99：

```php
    protected function __getPrioritisedTag($attribute)
    {
        $tags = array();
        $overridden_tags = array();
        $temp_mapping = array();
        if (isset($attribute['EventTag'])) {
            foreach ($attribute['EventTag'] as $i => $tag) {
                $tags[] = $tag;
                $tagBaseName = $this->__extractTagBasename($tag['Tag']['name'])['base'];
                $temp_mapping[$tagBaseName][] = $i;
            }
        }
        if (isset($attribute['AttributeTag'])) {
            foreach ($attribute['AttributeTag'] as $tag) {
                $tagBaseName = $this->__extractTagBasename($tag['Tag']['name'])['base'];
                if (!empty($temp_mapping[$tagBaseName])) { // need to override event tag
                    foreach ($temp_mapping[$tagBaseName] as $i => $eventtag_index) {
                        $overridden_tags[] = array(
                            'EventTag' => $tags[$eventtag_index],
                            'AttributeTag' => $tag
                        );
                        if ($i === 0)  { // override first one
                            $tags[$eventtag_index] = $tag;
                        } else { // remove remaining overridden
                            unset($tags[$eventtag_index]);
                        }
                    }
                } else {
                    $tags[] = $tag;
                }
            }
        }
        return array('tags' => array_values($tags), 'overridden' => $overridden_tags);
```

- `__getPrioritisedTag($attribute)` 合并事件标签与属性标签：先把 `attribute['EventTag']` 全部加入 `$tags`，按基础段建立下标映射；再遍历 `AttributeTag`，若基础段与某事件标签相同，则用属性标签覆盖该事件标签（第一条替换，同基础段的后续事件标签被 `unset`），并把被覆盖关系记录到 `overridden`；基础段未出现过的属性标签直接追加。
- 这实现了“属性级标签覆盖事件级标签”的优先级：同一分类键下以属性标签为准，不同分类键则同时生效。返回 `['tags' => 重新索引后的标签, 'overridden' => 被覆盖记录]`。

原文件 `app/Model/DecayingModelsFormulas/Base.php` L102-130：

```php
    public function computeBasescore($model, $attribute)
    {
        $temp = $this->__getPrioritisedTag($attribute);
        $tags = $temp['tags'];
        $overridden_tags = $temp['overridden'];
        $taxonomy_effective_ratios = $this->__getRatioScore($model, $tags);
        $default_base_score = isset($model['DecayingModel']['parameters']['default_base_score']) ? $model['DecayingModel']['parameters']['default_base_score'] : 0 ;
        $base_score = 0;
        $flag_contain_matching_taxonomy = false;
        if (!empty($taxonomy_effective_ratios)) {
            foreach ($tags as $k => $tag) {
                $taxonomy = $this->__extractTagBasename($tag['Tag']['name'])['base'];
                if (isset($taxonomy_effective_ratios[$taxonomy])) {
                    $flag_contain_matching_taxonomy = true;
                    $base_score += $taxonomy_effective_ratios[$taxonomy] * $tag['Tag']['numerical_value'];
                }
            }
        }
        if (!$flag_contain_matching_taxonomy) {
            $base_score = $default_base_score;
        }
        return array(
            'base_score' => $base_score,
            'overridden' => $overridden_tags,
            'tags' => $tags,
            'taxonomy_effective_ratios' => $taxonomy_effective_ratios,
            'default_base_score' => $default_base_score
        );
    }
```

- `computeBasescore($model, $attribute)` 先取合并后的标签与有效权重占比，再遍历标签：基础段在占比表中的，累加 `占比 × 标签数值价值`；只要出现至少一个匹配分类，就使用累加结果；否则回退 `default_base_score`（模型参数，缺失为 0）。
- 返回值包含 `base_score`、`overridden`、`tags`、`taxonomy_effective_ratios`、`default_base_score`，便于解释“为什么这个属性得这个基础分”。未参与 `base_score_config` 的分类标签不贡献分数。

原文件 `app/Model/DecayingModelsFormulas/Base.php` L133-166：

```php
    final public function computeCurrentScore($user, $model, $attribute, $base_score = false, $last_sighting_timestamp = false)
    {
        if ($base_score === false) {
            $base_score = $this->computeBasescore($model, $attribute)['base_score'];
        }
        $this->Sighting = ClassRegistry::init('Sighting');
        if ($last_sighting_timestamp === false) {
            $last_sighting = $this->Sighting->getLastSightingForAttribute($user, $attribute['id']);
            if (!empty($last_sighting)) {
                $last_sighting_timestamp = $last_sighting['Sighting']['date_sighting'];
            } elseif (!is_null($attribute['last_seen'])) {
                $last_sighting_timestamp = (new DateTime($attribute['last_seen']))->format('U');
            } else {
                $last_sighting_timestamp = $attribute['timestamp']; // if no sighting nor valid last_seen, take the last update time
            }
        }
        if ($attribute['timestamp'] > $last_sighting_timestamp) { // The attribute was modified after the last sighting
            if (!is_null($attribute['last_seen'])) {
                $last_sighting_timestamp = (new DateTime($attribute['last_seen']))->format('U');
            } else {
                $last_sighting_timestamp = $attribute['timestamp'];
            }
        }
        $timestamp = time();
        if ($this::REQUIRES_SIGHTINGS) {
            $attribute['Sighting'] = $this->Sighting->listSightings($user, $attribute['id'], 'attribute', false, false, false);
        }
        $elapsedTime = max(0, $timestamp - $last_sighting_timestamp);
        $scores = array(
            'score' => $this->computeScore($model, $attribute, $base_score, $elapsedTime),
            'base_score' => $base_score
        );
        return $scores;
    }
```

- `computeCurrentScore($user, $model, $attribute, $base_score = false, $last_sighting_timestamp = false)`：基础分未给时现算；否则取 `Sighting->getLastSightingForAttribute($user, $attribute['id'])` 的最后观测时间，没有观测时依次退到 `last_seen`、属性 `timestamp`（最后更新时间）。
- 若属性 `timestamp` 晚于最后观测时间（属性在观测后被修改），把计时起点改为 `last_seen`（若存在）或属性 `timestamp`。随后 `elapsedTime = max(0, now - 计时起点)`；只有公式常量 `REQUIRES_SIGHTINGS` 为真时，才把该属性完整 `Sighting` 列表放进 `$attribute['Sighting']` 再调 `computeScore()`。
- 返回 `['score' => ..., 'base_score' => ...]`。`timestamp` 单位是 Unix 秒；`last_seen` 通过 `new DateTime(...)->format('U')` 转时间戳，若值不是可解析日期会抛异常（未在运行环境验证异常处理路径）。

原文件 `app/Model/DecayingModelsFormulas/Base.php` L168-182：

```php
    final public function computeEventScore($user, $model, $event, $base_score = false)
    {
        $this->Sighting = ClassRegistry::init('Sighting');
        $base_score = $this->computeBasescore($model, $event)['base_score'];
        $last_timestamp = $event['Event']['publish_timestamp'];
        $timestamp = time();
        if ($this::REQUIRES_SIGHTINGS) {
            $event['Sighting'] = $this->Sighting->listSightings($user, $event['id'], 'context', false, false, false);
        }
        $scores = array(
            'score' => $this->computeScore($model, $event, $base_score, $timestamp - $last_timestamp),
            'base_score' => $base_score
        );
        return $scores;
    }
```

- `computeEventScore($user, $model, $event, $base_score = false)` 与属性分平行：基础分用 `computeBasescore($model, $event)`，计时起点固定为事件 `publish_timestamp`，经过时间为 `now - publish_timestamp`；`REQUIRES_SIGHTINGS` 为真时把事件的 `Sighting` 列表（`listSightings(..., 'context', ...)`）挂到事件上再计算。事件级评分因此只看发布时间与事件标签，不追踪单个属性更新时间。

## 6. 三种公式的具体计算

原文件 `app/Model/DecayingModelsFormulas/Polynomial.php` L10-25：

```php
    public function computeScore($model, $attribute, $base_score, $elapsed_time)
    {
        if ($elapsed_time < 0) {
            return $base_score;
        }
        $decay_speed = $model['DecayingModel']['parameters']['decay_speed'];
        $lifetime = $model['DecayingModel']['parameters']['lifetime']*24*60*60;
        $score = $base_score * (1 - pow($elapsed_time / $lifetime, 1 / $decay_speed));
        return $score < 0 ? 0 : $score;
    }

    public function isDecayed($model, $attribute, $score)
    {
        $threshold = $model['DecayingModel']['parameters']['threshold'];
        return $threshold > $score;
    }
```

- `Polynomial::computeScore()`：若 `$elapsed_time < 0` 直接返回基础分；否则取 `decay_speed` 与以天为单位换算成秒的 `lifetime`（`lifetime * 24 * 60 * 60`），计算 `score = base_score * (1 - pow(elapsed_time / lifetime, 1 / decay_speed))`；结果小于 0 时截为 0。
- `isDecayed()` 用 `threshold > score` 判断衰减：阈值是模型参数 `threshold`，分数严格低于阈值即视为已衰减。基础分来自 `computeBasescore()`，不在此函数内重算。

原文件 `app/Model/DecayingModelsFormulas/PolynomialExtended.php` L28-47：

```php
    public function computeScore($model, $attribute, $base_score, $elapsed_time)
    {
        $score = parent::computeScore($model, $attribute, $base_score, $elapsed_time);

        // handle `retention` taxonomy tags 
        $temp = $this->__getPrioritisedTag($attribute);
        $tags = $temp['tags'];
        foreach ($tags as $tag) {
            $tagname = $tag['Tag']['name'];
            if (isset($this->retention_taxonomy[$tagname])) {
                $timestamp = intval($attribute['timestamp']);
                $now = time();
                $eol_time = $this->retention_taxonomy[$tagname] * 24 * 60 * 60; // `retention` taxonomy numerical_value are in seconds
                if (($now - $timestamp) > $eol_time) {
                    return 0;
                }
            }
        }
        return $score < 0 ? 0 : $score;
    }
```

- `PolynomialExtended::computeScore()` 先调用父类多项式公式，再对合并后的标签逐个检查是否命中 `Retention` 分类（构造时从 `Taxonomy` 表按 `LOWER(namespace) = 'retention'` 读取条目并建立 `tag => numerical_value` 映射）。
- 命中时按属性 `timestamp` 与当前时间差计算 `($now - $timestamp) > 数值 × 24 × 60 × 60` 则返回 0。这里代码注释写的是“数值单位是秒”，但乘法把数值当作“天”转换为秒（`× 86400`）；两处口径冲突，实际行为以代码为准，阅读配置时应确认 `retention` 分类的 `numerical_value` 是按天还是秒填写。
- 构造时若 `Retention` 分类不存在会抛 `Exception`，因此使用该公式前必须先导入并启用对应分类。

原文件 `app/Model/DecayingModelsFormulas/Sightings.php` L12-43：

```php
    public function computeScore($model, $attribute, $base_score, $elapsed_time)
    {
        $settings = $model['DecayingModel']['parameters']['settings'];
        $minimum_sightings = isset($settings['minimum_sightings']) ? $settings['minimum_sightings'] : 1;
        $true_positive_offset = isset($settings['true_positive_offset']) ? $settings['true_positive_offset'] : 0;
        $false_positive_offset = isset($settings['false_positive_offset']) ? $settings['false_positive_offset'] : 0;

        $sightings = $attribute['Sighting'];
        $true_positives = array_filter($sightings, function ($item) {
                return $item['Sighting']['type'] == '0';
        });

        $total_count = count($sightings);
        $true_positive_count = count($true_positives);

        // $minimum_sightings should be checked before adding the offsets, otherwise
        // the offsets will count as sightings.
        if ($total_count < $minimum_sightings) {
                return $base_score;
        }

        $total_count = $total_count + $true_positive_offset + $false_positive_offset;
        $true_positive_count = $true_positive_count + $true_positive_offset;

        return $true_positive_count / $total_count * $base_score;
    }

    public function isDecayed($model, $attribute, $score)
    {
        $threshold = $model['DecayingModel']['parameters']['threshold'];
        return $threshold > $score;
    }
```

- `Sightings` 公式常量 `REQUIRES_SIGHTINGS = true`，因此基类会传入该属性的完整 `Sighting` 列表。`computeScore()` 读取 `settings` 中的 `minimum_sightings`（默认 1）、`true_positive_offset`（默认 0）、`false_positive_offset`（默认 0）。
- 统计 `type == '0'` 的观测为真阳性；总数小于 `minimum_sightings` 时直接返回基础分（偏移量不参与“是否满足最小观测数”的判断，L27-29 注释明确说明）。满足后总数加上真假阳性偏移量、真阳性数只加真阳性偏移量，得分为 `真阳性数 / 总数 × base_score`。
- 注意该公式完全不用 `$elapsed_time`，即分数不随时间衰减，只反映观测比例；`false-positive` 增加分母，`expiration`（类型 2）也会被计入 `$sightings` 总数但不计入真阳性，从而压低分数。

## 7. 衰减模型评分入口与超时曲线

原文件 `app/Model/DecayingModel.php` L482-596：

```php
    public function getScoreOvertime($user, $model_id, $attribute_id, $model_overrides)
    {
        $this->Attribute = ClassRegistry::init('MispAttribute');
        $attribute = $this->Attribute->fetchAttributes($user, array(
            'conditions' => array('Attribute.id' => $attribute_id),
            'contain' => array('AttributeTag' => array('Tag')),
            'flatten' => 1
        ));
        if (empty($attribute)) {
            throw new NotFoundException(__('Attribute not found'));
        } else {
            $attribute = $attribute[0];
            $tagConditions = array('EventTag.event_id' => $attribute['Attribute']['event_id']);
            $temp = $this->Attribute->Event->EventTag->find('all', array(
                'recursive' => -1,
                'contain' => array('Tag'),
                'conditions' => $tagConditions
            ));
            foreach ($temp as $tag) {
                $tag['EventTag']['Tag'] = $tag['Tag'];
                unset($tag['Tag']);
                $attribute['Attribute']['EventTag'][] = $tag['EventTag'];
            }
            $attribute['Attribute']['AttributeTag'] = $attribute['AttributeTag'];
            unset($attribute['AttributeTag']);
        }
        $model = $this->fetchModel($user, $model_id, true);
        if (empty($model)) {
            throw new NotFoundException(__('No Decaying Model with the provided ID exists'));
        }
        if (!empty($model_overrides)) {
            $model = $this->overrideModelParameters($model, $model_overrides);
        }
        $this->Computation = $this->getModelClass($model);
        $this->Sighting = ClassRegistry::init('Sighting');
        $sightings = $this->Sighting->listSightings($user, $attribute_id, 'attribute', false, 0, false);
        if (empty($sightings)) {
            if (!is_null($attribute['Attribute']['last_seen'])) {
                $falseSighting = (new DateTime($attribute['Attribute']['last_seen']))->format('U');
            } else {
                $falseSighting = $attribute['Attribute']['timestamp'];
            }
            $sightings = array(array('Sighting' => array('date_sighting' => $falseSighting))); // simulate a Sighting nonetheless
        }
        foreach ($sightings as $i => $sighting) {
            $sightings[$i]['Sighting']['rounded_timestamp'] = $this->round_timestamp_to_hour($sighting['Sighting']['date_sighting']);
        }
        // get start time
        $start_time = $attribute['Attribute']['timestamp'];
        if (!is_null($attribute['Attribute']['last_seen'])) {
            $start_time = (new DateTime($attribute['Attribute']['last_seen']))->format('U');
        }
        $start_time = $sightings[0]['Sighting']['date_sighting'] < $start_time ? $sightings[0]['Sighting']['date_sighting'] : $start_time;
        $start_time = intval($start_time);
        $start_time = $this->round_timestamp_to_hour($start_time);
        // get end time
        $last_sighting_timestamp = $sightings[count($sightings)-1]['Sighting']['date_sighting'];
        if ($attribute['Attribute']['timestamp'] > $last_sighting_timestamp) { // The attribute was modified after the last sighting, simulate a Sighting
            if (!is_null($attribute['Attribute']['timestamp'])) {
                $falseSighting = (new DateTime($attribute['Attribute']['last_seen']))->format('U');
            } else {
                $falseSighting = $attribute['timestamp'];
            }
            $sightings[count($sightings)] = array(
                'Sighting' => array(
                    'date_sighting' => $falseSighting,
                    'type' => 0, 
                    'rounded_timestamp' => $this->round_timestamp_to_hour($falseSighting)
                )
            );
            if (!is_null($attribute['Attribute']['timestamp'])) {
                $last_sighting_timestamp = (new DateTime($attribute['Attribute']['last_seen']))->format('U');
            } else {
                $last_sighting_timestamp = $attribute['Attribute']['timestamp'];
            }
        }
        $end_time = $last_sighting_timestamp + $model['DecayingModel']['parameters']['lifetime']*24*60*60;
        $end_time = $this->round_timestamp_to_hour($end_time);
        $base_score_config = $this->Computation->computeBasescore($model, $attribute['Attribute']);
        $base_score = $base_score_config['base_score'];

        // generate time range from oldest timestamp to last decay, resolution is hours
        $score_overtime = array();
        $rounded_sightings = array();
        $sighting_index = 0;
        if ($this->Computation::REQUIRES_SIGHTINGS) {
            $all_sighting_index = 0;
            $all_sightings = $this->Sighting->listSightings($user, $attribute_id, 'attribute', false, false, false);
        }
        for ($t=$start_time; $t < $end_time; $t+=3600) {
            // fetch closest sighting to the current time
            $sighting_index = $this->getClosestSighting($sightings, $t, $sighting_index);
            $last_sighting = $sightings[$sighting_index]['Sighting']['rounded_timestamp'];
            $elapsed_time = max(0, $t - $last_sighting);
            if ($this->Computation::REQUIRES_SIGHTINGS) {
                $all_sighting_index = $this->getClosestSighting($all_sightings, $t, $all_sighting_index);
                $attribute['Attribute']['Sighting'] = array_slice($all_sightings, 0, $all_sighting_index);
            }
            $score_overtime[$t] = $this->Computation->computeScore($model, $attribute['Attribute'], $base_score, $elapsed_time);
        }
        $csv = 'date,value' . PHP_EOL;
        foreach ($score_overtime as $t => $v) {
            $csv .= (new DateTime())->setTimestamp($t)->format('Y-m-d H:i:s') . ',' . $v . PHP_EOL;
        }
        return array(
            'csv' => $csv,
            'sightings' => $sightings,
            'base_score_config' => $base_score_config,
            'last_sighting' => $sightings[count($sightings)-1],
            'current_score' => $this->Computation->computeCurrentScore($user, $model, $attribute['Attribute'], $base_score, $last_sighting_timestamp)['score'],
            'Model' => $model['DecayingModel']
        );
    }

    // Get closest the Sighting for a given time
```

- `getScoreOvertime($user, $model_id, $attribute_id, $model_overrides)` 是“分数随时间变化”的展示/解释入口：先 `fetchAttributes()` 取属性及属性标签，并把事件标签并入 `Attribute['EventTag']`；再 `fetchModel($user, $model_id, true)`，可用 `$model_overrides` 覆盖参数。
- 没有观测记录时（`listSightings()` 为空），用属性 `last_seen`（转 Unix 时间）或属性 `timestamp` 构造一条“假观测”；随后给每条观测补 `rounded_timestamp`（`round_timestamp_to_hour()` **floor** 到整小时）。
- 起点取属性 `timestamp` 与 `last_seen`（若有）中较早者，与首条观测时间比较取更早值并 rounded；终点取最后一条观测时间或属性更新时间（属性更新时间晚于最后观测时再补一条假观测），加上 `lifetime` 天并 rounded。
- 以小时为步长从起点遍历到终点：用 `getClosestSighting()` 找当前时间最近观测，`elapsed_time = max(0, t - 最近观测 rounded 时间)`；`REQUIRES_SIGHTINGS` 时把截至当前的观测切片放进 `Attribute['Sighting']`，调用 `computeScore()` 得到每小时分数。最终返回 CSV（`date,value` 表头）、观测列表、基础分配置、最后观测、当前分与模型信息。
- 这里有两处 static 观察值得记录：起点/终点都用 `round_timestamp_to_hour(..., floor=1)`，但循环条件是 `$t < $end_time`；并且 L539-544 在“属性更新时间晚于最后观测”分支里用 `last_seen` 构造假观测却把 `$last_sighting_timestamp` 也设为 `last_seen`（在 `last_seen` 为空的情况下会尝试 `new DateTime(null)`）。这些边界行为需在运行环境验证，不能从静态阅读推断实际展示结果。
- 本节选覆盖 `getScoreOvertime()` 主体并延伸到 `getClosestSighting()` 开头一行（L596）；`getClosestSighting()` 其余部分及 `overrideModelParameters()`、`attachScoresToAttribute()`、`attachScoresToEvent()` 等函数（L597-624 起）未在本节展开。

原文件 `app/Model/DecayingModel.php` L707-724：

```php
    public function getScore($attribute, $model, $user=false)
    {
        if (is_numeric($attribute) && $user !== false) {
            $this->Attribute = ClassRegistry::init('MispAttribute');
            $attribute = $this->Attribute->fetchAttributes($user, array(
                'conditions' => array('Attribute.id' => $attribute),
                'contain' => array('AttributeTag' => array('Tag'))
            ));
        }
        if (is_numeric($model) && $user !== false) {
            $model = $this->fetchModel($user, $model);
            if (empty($model)) {
                throw new NotFoundException(__('No Decaying Model with the provided ID exists'));
            }
        }
        $this->Computation = $this->getModelClass($model);
        return $this->Computation->computeCurrentScore($user, $model, $attribute);
    }
```

- `getScore($attribute, $model, $user = false)` 支持传属性 id 或属性数组、模型 id 或模型数组；传 id 时会按 `$user` 取属性与模型（`fetchAttributes()`、`fetchModel()`），模型不存在抛 `NotFoundException`。最后根据模型 `formula` 取公式类并调用 `computeCurrentScore()`。

原文件 `app/Model/DecayingModel.php` L732-745：

```php
    public function isEventDecayed(array $model, float $score): bool
    {
        $threshold = $model['DecayingModel']['parameters']['threshold'];
        return $threshold > $score;
    }

    public function isDecayed($attribute, $model, $score=false, $user=false)
    {
        if ($score === false) {
            $score = $this->getScore($attribute, $model, $user)['score'];
        }
        $this->Computation = $this->getModelClass($model);
        return $this->Computation->isDecayed($model, $attribute, $score);
    }
```

- `isEventDecayed(array $model, float $score)` 直接比较 `threshold > score`；`isDecayed($attribute, $model, $score = false, $user = false)` 未给分数时先 `getScore()` 取分，再委托公式类 `isDecayed()` 判断。这两个入口让界面/API 可以用统一方式标记“已衰减”。

## 8. 静态观察与未覆盖说明

- **“不可变”与 expiration 覆盖**：`captureSightings()` 按 UUID 跳过已有观测，`saveSightings()` 也按 UUID 幂等；但 `saveSightings()` 对 `type = 2` 先删除同组织同属性既有 expiration，属于可覆盖语义。审计时需要区分 `type = 2` 的正常覆盖与删除操作。
- **`last_sighting` 起点的边界**：`computeCurrentScore()` 在属性更新时间晚于最后观测时优先取 `last_seen`，否则取属性 `timestamp`；`getScoreOvertime()` 在“补假观测”分支取的是 `last_seen` 或 `attribute['timestamp']`（注意该分支代码里 `$attribute['timestamp']` 可能是未定义索引还是别名访问，静态看不出 `$attribute` 数组结构）。两处逻辑不完全一致，结果差异需实测。
- **Retention 单位冲突**：`PolynomialExtended` 的注释称 `retention` 数值单位为秒，但代码按“天 × 86400”换算；如果按注释填写秒值，实际过期时间会远长于预期。该冲突已在正文和注释中保留，需以源码行为为准。
- **未覆盖范围**：`Sighting::listSightings()`、`restSearch()` 的完整过滤与 ACL、`fetchGroupedSightings()`/统计/`attributesStatistics()`、`Sighting::afterSave()` 的 ZMQ/Kafka 开关来源、`Sighting::pushSightings()` 循环体与 `pullSightings()`、`DecayingModel::fetchModels()`/`fetchAllAllowedModels()` 的可见性、`DecayingModelMapping` 的映射逻辑、其它衰减公式文件（未归档，已归档仅四个 PHP 文件）、`Sightingdb` 的 `attachToAttributes()`/`requestStatus()` 未逐行注释或未覆盖。

复验方法：

1. 用固定提交 `e00656f43c0f4f7cf4c38911bf3ecb4766c4a911` 的 `MISP/MISP` 核对 `上游原文/MISP-2.5.56/` 下同名文件与 `SHA256SUMS.txt`。
2. 按代码块前标注的行号范围定位原文；重点复核 `Sighting.php` L880-975（expiration 覆盖与返回消息）、`DecayingModel.php` L482-596（小时步长、假观测与终点计算）以及 `PolynomialExtended.php` L28-47 的 Retention 单位。
3. 所有运行时行为（观测推送、衰减分实际计算、时区/时间解析、SightingDB HTTP 响应、`last_seen` 为空时的异常）均未在运行环境验证；需在隔离环境用带固定时间的测试数据复验。
