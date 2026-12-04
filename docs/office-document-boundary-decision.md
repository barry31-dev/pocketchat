# DOCX production boundary decision

2026-12-02 · Decision under [roadmap §4.2](chat-office-roadmap.zh-CN.md#42-第一个技术决定只比较两个生产方案).
Code baseline: **b82a7ce75e33f080c5db02c03de7a05a006d8076**. This decision
rejects adopting either candidate unchanged. It does not enable extraction or
complete P2. The [reading contract](office-document-reading.md#2-proposed-first-limits-and-fail-closed-admission),
including the 256 MiB production target, remains in force.

## 1. Two candidates and their disposition

| Candidate | Evidence and limit | Decision |
|---|---|---|
| A: the recorded macOS sandbox-exec worker with RLIMIT_AS / RLIMIT_DATA | Reuse the reading contract's OS-network refusal, timeout/kill/reap and fixed native memory observations. On the recorded macOS 27 / CPython 3.9.6 configuration, native AS/DATA installation returned EINVAL; successful baseline mappings do not prove a memory ceiling. | Not supported by this mechanism/configuration. No unchanged native probe was repeated. This is not a universal conclusion about macOS or another mechanism. |
| B: the current closed DOCX ZIP/SAX checker, reused unchanged as a bounded reader | ZIP byte, XML count and output limits do not bound allocations made before SAX application callbacks. A fixed namespace case below demonstrates simultaneous expanded-name copies at an admitted element. | Reject unchanged as proof of the 256 MiB bound. A revised reader needs an independently reviewed equivalent-protection argument before the reading contract can change. |

Source type **C**: pocketchat/office_document_admission.py, its admission tests,
and installed CPython 3.9.6 xml.sax.expatreader.ExpatParser.start_element_ns.
Verification **verified** by local source inspection at the baseline above.
This is separate from source type **V**, the three synthetic observations below,
and from the conditional calculation in §3.

## 2. Discriminating observation

The checker limits one expanded ZIP member to 2 MiB, total expanded content to
8 MiB, XML depth to 64, nodes to 100,000 and attributes plus pending namespace
declarations to 64 per element. startPrefixMapping counts declarations but
does not bound the namespace URI's length. startElementNS receives attributes
after native Expat and the SAX adapter have materialized expanded names.

The fixed ASCII fixture declares w and q on w:document, with
q = "urn:" + "x" * U, then places 64 distinct q:a0 through q:a63 attributes,
each with value v, on its child w:body. The child also contains one ordinary
w:p/w:r/w:t with text Safe. Other package parts come from the existing
admission-test parts() helper; package() uses ZIP_STORED. The declarations have
already been counted/reset before the child's callback, so this input reaches
package_checked, with text_extracted=false.

At that callback, the installed SAX adapter still holds 64 distinct native
expanded-name string keys. Its aname.split() has also created 64 distinct
namespace-URI strings in tuple keys for the application attribute map.
Identity checks observed **128 distinct strings alive simultaneously**, not
128 references to one string. The raw ZIP and the checked member are also two
distinct live byte objects. The sum below counts each object once using
sys.getsizeof; it excludes dictionaries, tuple keys, native Expat state,
other bytes, interpreter, allocator overhead and instrumentation objects.

Source type **V**, verification **verified**: three separate local child
processes; Python 3.9.6, Expat 2.2.8, Darwin 27.0.0, arm64; exit **0** each.
All three returned package_checked, text_extracted=false and the same
128-string/two-byte-object identity counts. These are synthetic observations,
not user acceptance or platform-wide resource enforcement.

| URI payload U (bytes) | XML member (bytes) | Raw ZIP (bytes) | 128 strings (bytes) | Two input byte objects (bytes) | Counted live-object sum (bytes) |
|---:|---:|---:|---:|---:|---:|
| 1,024 | 1,819 | 2,723 | 138,230 | 4,608 | 142,838 |
| 65,536 | 66,331 | 67,235 | 8,395,766 | 133,632 | 8,529,398 |
| 262,144 | 262,939 | 263,843 | 33,561,590 | 526,848 | 34,088,438 |

The largest **executed** case's instrumented tracemalloc peak was 67,089,169
bytes and child peak RSS was 93,683,712 bytes. These include observation overhead;
neither is an uninstrumented production bound. No near-ceiling allocation was
run, and these results are not inherited by Python 3.13, another Expat build,
another OS, PDF, or an optional format library.

### Bounded reproduction

From the package root, use the existing admission-test helpers and the fixture
shape above; restrict U to **1,024, 65,536 or 262,144**. Wrap
_XML.startElementNS with unittest.mock.patch.object, retaining the original
call. Only for word/document.xml and (W, "body"):

1. Read the calling SAX frame's attrs dictionary and collect its string keys.
2. Collect key[0] from the application attrs.keys(); assert 64 distinct URI
   identities and 128 distinct string identities across both collections.
3. Read the live _xml_check frame's data and check_docx_package frame's raw;
   assert two distinct byte identities. Sum sys.getsizeof once per ID.
4. Call the original handler, retain its result, and record the runtime, Expat
   version, lengths, identity counts and exit code. tracemalloc and
   resource.getrusage are supplementary observations only.

This instrument observes existing live strings; it does not synthesize the
expanded names it counts. Do not turn this procedure into a parser endpoint or
extend the fixture toward the production ceiling as an unguarded stress test.

## 3. Conditional bound, separate from execution

Source type **project interpretation**, verification **unverified** for the
unexecuted maximum-sized case. On the observed representation, increasing U by
one ASCII byte increases the 128 distinct strings and two live input byte
objects by **130 bytes** total. All three observations agree with this slope.
The fixed XML overhead is 795 bytes. At the 2 MiB member ceiling:

~~~text
Umax = 2,097,152 - 795 = 2,096,357
L(Umax) = 34,088,438 + 130 × (2,096,357 - 262,144)
        = 272,536,128 bytes
256 MiB = 268,435,456 bytes
~~~

This sum exceeds the target before the excluded objects are counted, **if the
same native/parser representation reaches that callback at Umax**. The maximum
case was **not run**. A prior native refusal or different allocation behavior
at that size was **not verified**. The conclusion is therefore that the current
limits and small-file successes do not establish the required memory proof;
this document does not claim a measured greater-than-256-MiB RSS violation.
Attribute-limit refusal at a later application callback cannot by itself close
a pre-callback allocation gap. Rejected inputs require the same protection.

## 4. Reopen conditions and retained user boundary

Reopen B only with new discriminating evidence and a revised argument that:

- bounds namespace URI/name expansion and all simultaneous native/Python
  attributes **before** the application callback, including refused inputs;
- gives a complete peak-memory inequality for the exact supported
  Python/pyexpat/Expat builds, including baseline, ZIP copies, native state,
  strings/maps, depth, output and allocator overhead;
- establishes equivalent external-I/O refusal, deadline/cancellation,
  termination and cleanup behavior; and
- revises the reading contract and independently verifies the resulting guard
  before connecting arbitrary binary input to extraction.

Reopen A only for a named supported mechanism/configuration with actual memory
refusal plus the remaining network, termination and cleanup evidence. Repeating
the recorded EINVAL experiment, or polling RSS, does not satisfy that condition.

Both reference lines remain in use: ChatGPT R-G-CTX / R-G-RUN and Claude
R-C-CTX / R-CD-ID / R-C-FLOW inform explicit host admission, refusal and
capability separation through synthesis **M05/M07**. Neither line proves
arbitrary DOCX/PDF isolation; **M08 remains a named evidence gap**. See the
[versioned synthesis](chatgpt-claude-reference.zh-CN.md). No proprietary source
was copied and no prohibited source was accessed.

DOCX/PDF extraction stays disabled; the metadata-only package check remains
unchanged. A07–A09's two-client inspect/select/atomic-accept/Q&A citations,
reopening, changed-file handling, failures/cancellation and backup recovery are
**not done**. Full product tests, builds, real-provider requests, human acceptance
and new native isolation probes were **not run** for this docs-only decision.
This is a production-boundary decision checkpoint, not a delivered reading
feature or a formal release. With both unchanged candidates rejected, roadmap
§4.2 permits the existing TXT/Markdown/CSV revision-and-versioned-export subset
as the next main line. Its bounded contract and completion checks are recorded
in [P3 text authoring subset](office-text-subset.md) before implementation. Binary
reading is reopened only under the evidence conditions above.
