# Notice Framework

One of the easiest ways to customize Zeek is writing a local notice policy.
Zeek can detect a large number of potentially interesting situations, and the
notice policy hook identifies which of them the user wants to be acted upon in
some manner. In particular, the notice policy can specify actions to be taken,
such as sending an email or compiling regular alarm emails. This page gives an
introduction into writing such a notice policy.

## Overview

Let’s start with a little bit of background on Zeek’s philosophy on reporting
things. Zeek ships with a large number of policy scripts which perform a wide
variety of analyses. Most of these scripts monitor for activity which might be
of interest for the user. However, none of these scripts determines the
importance of what it finds itself. Instead, the scripts only flag situations
as *potentially* interesting, leaving it to the local configuration to define
which of them are in fact actionable. This decoupling of detection and
reporting allows Zeek to address the different needs that different sites have.
Definitions of what constitutes an attack or even a compromise differ quite a
bit between environments, and activity deemed malicious at one site might be
fully acceptable at another.

Whenever one of Zeek’s analysis scripts sees something potentially interesting
it flags the situation by calling the `NOTICE` function and giving it
a single `Notice::Info` record. A Notice has a
`Notice::Type`, which reflects the kind of activity that has been
seen, and it is usually also augmented with further context about the
situation.

More information about raising notices can be found in the [Raising
Notices](notice.md) section.

Once a notice is raised, it can have any number of actions applied to it by
writing `Notice::policy` hooks which are described in the
[Notice Policy](notice.md) section below. Such actions can for
example send email to configured address(es), or simply ignore the
notice. Currently, the following actions are defined:

| Action | Description |
| --- | --- |
| `Notice::ACTION_LOG` | Write the notice to the `Notice::LOG` logging stream. |
| `Notice::ACTION_ALARM` | Log into the `Notice::ALARM_LOG` stream which will rotate<br>hourly and email the contents to the email address or addresses in the<br>`Notice::Info$email_dest` field of that notice's `Notice::Info` record. |
| `Notice::ACTION_EMAIL` | Send the notice in an email to the email address or addresses in the<br>`Notice::Info$email_dest` field of that notice's `Notice::Info` record. |
| `Notice::ACTION_PAGE` | Send an email to the email address or addresses in the<br>`Notice::Info$email_dest` field of that notice's `Notice::Info` record. |

How these notice actions are applied to notices is discussed in the
[Notice Policy](notice.md) and [Notice Policy Shortcuts](notice.md) sections.

## Processing Notices

### Notice Policy

The hook `Notice::policy` provides the mechanism for applying actions
and generally modifying the notice before it’s sent onward to the action
plugins.  Hooks can be thought of as multi-bodied functions and using them
looks very similar to handling events. The difference is that they don’t go
through the event queue like events. Users can alter notice processing by
directly modifying fields in the `Notice::Info` record given as the
argument to the hook.

Here’s a simple example which tells Zeek to send an email for all notices of
type `SSH::Password_Guessing` if the guesser attempted to log in to
the server at `192.168.56.103`:

notice_ssh_guesser.zeek

```zeek
@load protocols/ssh/detect-bruteforcing

redef SSH::password_guesses_limit=10;

hook Notice::policy(n: Notice::Info)
    {
    if ( n$note == SSH::Password_Guessing && /192\.168\.56\.103/ in n$sub )
        {
        add n$actions[Notice::ACTION_EMAIL];
        n$email_dest = "ssh_alerts@example.net";
        }
    }
```

```console
$ zeek -C -r ssh/sshguess.pcap notice_ssh_guesser.zeek
$ cat notice.log
```

```
#separator \x09
#set_separator    ,
#empty_field      (empty)
#unset_field      -
#path     notice
#open     2018-12-13-22-56-35
#fields   ts      uid     id.orig_h       id.orig_p       id.resp_h       id.resp_p       fuid    file_mime_type  file_desc       proto   note    msg     sub     src     dst     p       n       peer_descr      actions email-dest   suppress_for    dropped remote_location.country_code    remote_location.region  remote_location.city    remote_location.latitude        remote_location.longitude
#types    time    string  addr    port    addr    port    string  string  string  enum    enum    string  string  addr    addr    port    count   string  set[enum]       set[string]   interval        bool    string  string  string  double  double
1427726759.303199 -       -       -       -       -       -       -       -       -       SSH::Password_Guessing  192.168.56.1 appears to be guessing SSH passwords (seen in 10 connections).     Sampled servers:  192.168.56.103, 192.168.56.103, 192.168.56.103, 192.168.56.103, 192.168.56.103        192.168.56.1    -       -       -       -       Notice::ACTION_EMAIL,Notice::ACTION_LOG  ssh_alerts@example.net    3600.000000     F       -       -       -       -       -
#close    2018-12-13-22-56-35
```

> **note**
> Keep in mind that the semantics of the `SSH::Password_Guessing`
> notice are such that it is only raised when Zeek heuristically detects a
> failed login.

Hooks can also have priorities applied to order their execution like events
with a default priority of 0. Greater values are executed first. Setting a hook
body to run before default hook bodies might look like this:

```zeek
hook Notice::policy(n: Notice::Info) &priority=5
    {
    # Insert your code here.
    }
```

Hooks can also abort later hook bodies with the `break` keyword. This
is primarily useful if one wants to completely preempt processing by lower
priority `Notice::policy` hooks.

### Notice Policy Shortcuts

Although the notice framework provides a great deal of flexibility and
configurability there are many times that the full expressiveness isn’t needed
and actually becomes a hindrance to achieving results. The framework provides a
default `Notice::policy` hook body as a way of giving users the
shortcuts to easily apply many common actions to notices.

These are implemented as sets and tables indexed with a
`Notice::Type` enum value. The following table shows and describes
all of the variables available for shortcut configuration of the notice
framework.

| Variable name | Description |
| --- | --- |
| `Notice::ignored_types` | Adding a `Notice::Type` to this set results in the notice being<br>ignored. It won’t have any other action applied to it, not even<br>`Notice::ACTION_LOG`. |
| `Notice::emailed_types` | Adding a `Notice::Type` to this set results in<br>`Notice::ACTION_EMAIL` being applied to the notices of that<br>type. |
| `Notice::alarmed_types` | Adding a `Notice::Type` to this set results in<br>`Notice::ACTION_ALARM` being applied to the notices of that<br>type. |
| `Notice::not_suppressed_types` | Adding a `Notice::Type` to this set results in that notice no<br>longer undergoing the normal notice suppression that would take place. Be<br>careful when using this in production it could result in a dramatic<br>increase in the number of notices being processed. |
| `Notice::type_suppression_intervals` | This is a table indexed on `Notice::Type` and yielding an<br>interval. It can be used as an easy way to extend the default suppression<br>interval for an entire `Notice::Type` without having to create<br>a whole `Notice::policy` entry and setting the<br>`$suppress_for` field. |

## Raising Notices

A script should raise a notice for any occurrence that a user may want to be
notified about or take action on. For example, whenever the base SSH analysis
script sees enough failed logins to a given host, it raises a notice of the
type `SSH::Password_Guessing`. The code in the base SSH analysis
script which raises the notice looks like this:

```zeek
NOTICE([$note=Password_Guessing,
        $msg=fmt("%s appears to be guessing SSH passwords (seen in %d connections).", key$host, r$num),
        $src=key$host,
        $identifier=cat(key$host)]);
```

`NOTICE` is a normal function in the global namespace which wraps a
function within the Notice namespace. It takes a single argument of the
`Notice::Info` record type. The most common fields used when raising
notices are described in the following table:

| Field name | Description |
| --- | --- |
| `note` | This field is required and is an enum value which represents the notice<br>type. |
| `msg` | This is a human readable message which is meant to provide more<br>information about this particular instance of the notice type. |
| `sub` | This is a sub-message meant for human readability but will frequently<br>also be used to contain data meant to be matched with the<br>`Notice::policy`. |
| `conn` | If a connection record is available when the notice is being raised and<br>the notice represents some attribute of the connection, then the<br>connection record can be given here. Other fields such as `id` and `src`<br>will automatically be populated from this value. |
| `id` | If a `conn_id` record is available when the notice is being<br>raised and the notice represents some attribute of the connection, then<br>the connection can be given here. Other fields such as `src` will<br>automatically be populated from this value. |
| `src` | If the notice represents an attribute of a single host then it’s possible<br>that only this field should be filled out to represent the host that is<br>being “noticed”. |
| `n` | This normally represents a number if the notice has to do with some<br>number. It’s most frequently used for numeric tests in the<br>`Notice::policy` for making policy decisions. |
| `identifier` | This represents a unique identifier for this notice. This field is<br>described in more detail in the [Automated Suppression](notice.md) section. |
| `suppress_for` | This field can be set if there is a natural suppression interval for the<br>notice that may be different than the default value. The value set to<br>this field can also be modified by a user’s `Notice::policy` so<br>the value is not set permanently and unchangeably. |

When writing Zeek scripts that raise notices, some thought should be given to
what the notice represents and what data should be provided to give a consumer
of the notice the best information about the notice. If the notice is
representative of many connections and is an attribute of a host (e.g., a
scanning host) it probably makes most sense to fill out the `src` field and
not give a connection or `conn_id`. If a notice is representative of
a connection attribute (e.g. an apparent SSH login) then it makes sense to fill
out either `Notice::Info$conn` or `Notice::Info$id`
based on the data that is available when the notice is raised.

Using care when inserting data into a notice will make later analysis easier
when only the data to fully represent the occurrence that raised the notice is
available. If complete connection information is included when an SSL server
certificate is expiring, for example, the logs will be very confusing because
the connection that the certificate was detected on is a side topic to the fact
that an expired certificate was detected. It’s possible in many cases that two
or more separate notices may need to be generated. As an example, one could be
for the detection of the expired SSL certificate and another could be for if
the client decided to go ahead with the connection neglecting the expired
certificate.

## Automated Suppression

The notice framework supports suppression for notices if the author of the
script that is generating the notice has indicated to the notice framework how
to identify notices that are intrinsically the same. Identification of these
“intrinsically duplicate” notices is implemented with an optional field in
`Notice::Info` records named `Notice::Info$identifier`
which is a simple string. If the `Notice::Info$identifier` and
`Notice::Info$note` fields are the same for two notices, the notice
framework actually considers them to be the same thing and
can use that information to suppress duplicates for a configurable period of
time.

> **note**
> If the `identifier` is left out of a notice, no notice suppression takes
> place due to the framework’s inability to identify duplicates. This could be
> completely legitimate usage if no notices could ever be considered to be
> duplicates.

The `Notice::Info$identifier` field typically comprises several pieces of data related to
the notice that when combined represent a unique instance of that notice. Here
is an example of the script
[/scripts/policy/protocols/ssl/validate-certs.zeek](https://github.com/zeek/zeek-docs/blob/a30a11fb6da620d61a8722d57a7f4ae8a73566f8/scripts/policy/protocols/ssl/validate-certs.zeek.rst) raising a notice for
session negotiations where the certificate or certificate chain did not
validate successfully against the available certificate authority certificates.

```zeek
NOTICE([$note=SSL::Invalid_Server_Cert,
        $msg=fmt("SSL certificate validation failed with (%s)", c$ssl$validation_status),
        $sub=c$ssl$subject,
        $conn=c,
        $identifier=cat(c$id$resp_h,c$id$resp_p,c$ssl$validation_status,c$ssl$cert_hash)]);
```

In the above example you can see that the `identifier` field contains a
string that is built from the responder IP address and port, the validation
status message, and the MD5 sum of the server certificate. Those fields in
particular are chosen because different SSL certificates could be seen on any
port of a host, certificates could fail validation for different reasons, and
multiple server certificates could be used on that combination of IP address
and port with the server_name SSL extension (explaining the addition of the MD5
sum of the certificate). The result is that if a certificate fails validation
and all four pieces of data match (IP address, port, validation status, and
certificate hash) that particular notice won’t be raised again for the default
suppression period.

Setting the `Notice::Info$identifier` field is left to those raising notices because it’s
assumed that the script author who is raising the notice understands the full
problem set and edge cases of the notice which may not be readily apparent to
users. If users don’t want the suppression to take place or simply want a
different interval, they can set a notice’s suppression interval to `0secs`
or delete the value from the `identifier` field in a
`Notice::policy` hook.

## Extending Notice Framework

There are a couple of mechanisms for extending the notice framework and adding
new capabilities.

### Configuring Notice Emails

If `Notice::mail_dest` is set, notices with an associated
e-mail action will be sent to that address. For additional
customization, users can use the `Notice::policy` hook to
modify the `Notice::Info$email_dest` field. The following example would result in three
separate e-mails:

```zeek
hook Notice::policy(n: Notice::Info)
  {
  n$email_dest = set(
      "snow.white@example.net",
      "doc@example.net",
      "happy@example.net,sleepy@example.net,bashful@example.net"
  );
  }
```

You can also use `Notice::policy` hooks to add extra information to
emails. The `Notice::Info` record contains a vector of strings named
`Notice::Info$email_body_sections` which Zeek will include verbatim when sending email.
An example of including some information from an HTTP request is included below.

```zeek
hook Notice::policy(n: Notice::Info)
  {
  if ( n?$conn && n$conn?$http && n$conn$http?$host )
    n$email_body_sections[|n$email_body_sections|] = fmt("HTTP host header: %s", n$conn$http$host);
  }
```

## Cluster Considerations

When running Zeek in a cluster, most of the information above stays the same.
Notices are generated, the `Notice::policy` hook is evaluated, and
any actions are run on the node which generated the notice (most often a worker
node). Of note to users/developers of Zeek is that any files or access needed
to run the notice actions must be available to the respective node(s).

The role of the manager is to receive and distribute notice suppression
information, so that duplicate notices do not get generated. Bear in mind that
some amount of latency is intrinsic in this synchronization, so it’s
possible that rapidly-generating notices will be duplicates. In this case, any
actions will also execute multiple times, once by each notice-generating
node.

## The Weird Log

A wide range of “weird” activity detected by Zeek can trigger corresponding
events that inform the script layer of this activity. These events exist at
various granularities, including `conn_weird`,
`flow_weird`, `net_weird`, `file_weird`, and
others. Built atop the notice framework, the [Weird](https://github.com/zeek/zeek-docs/blob/a30a11fb6da620d61a8722d57a7f4ae8a73566f8/scripts/base/frameworks/notice/weird.zeek.rst) module implements event handlers
that funnel the various “weirds” into the usual notice framework handlers. To
get an idea of the available weird-types, take a look at the
`Weird::actions` table, which defines default actions for the various
types of activity. Weirds generally do not indicate security-relevant activity
— they’re just, well, weird things that you generally wouldn’t expect to
happen, such as odd TCP state machine violations, unexpected HTTP header
constellations, or DNS message properties that fall outside of the relevant RFC
specifications. That is, don’t consider them actionable detections in an IDS
sense, though they might well provide meaningful additional clues for a
security incident.

The notice type for weirds is `Weird::Activity`. You have a wide range of actions at
your disposal for how to handle weirds: you can ignore them, log them, or have
them trigger notice, all at various reduction/filtering granularities (see the
`Weird::Action` enum values for details). For dynamic filtering, the
`Weird::ignore_hosts` and `Weird::weird_ignore` sets allow
exclusion of activity from reporting.

The framework provides a few additional tuning knobs. See
[/scripts/base/frameworks/notice/weird.zeek](https://github.com/zeek/zeek-docs/blob/a30a11fb6da620d61a8722d57a7f4ae8a73566f8/scripts/base/frameworks/notice/weird.zeek.rst) for details.


---

## 来源与格式说明

- 标题：Notice Framework；发布者：The Zeek Project。
- 原文：[frameworks/notice.rst](../../上游原文/frameworks/notice.rst)；[上游固定提交](https://github.com/zeek/zeek-docs/blob/a30a11fb6da620d61a8722d57a7f4ae8a73566f8/frameworks/notice.rst)。
- 版本：归档仓库提交 `a30a11fb6da620d61a8722d57a7f4ae8a73566f8`，不是当前稳定版承诺；取得时间：2026-12-20。
- 许可：[CC BY 4.0](../../上游原文/LICENSE)；[选材、版本和许可说明](../../来源与许可.md)。
- 本页是完整章目的 Markdown 阅读转换稿，不是翻译。标题、代码围栏、表格和图链接已转换；被 literalinclude 引用的示例展开为完整文件，原文的选行与高亮仍以 RST 为准。Zeek API 交叉引用保留为术语，未收文档链接指向上游。
- 上游文件原字节另存，未改写；命令、脚本和终端输出均为来源示例，本机未执行。适用条件和版本提示见正文。
- 上游原文字节 SHA-256：`f338b9aa7c8273fa7ea69455dbec835e96e5bd1e8d2782de13f4e1db833e804f`。
