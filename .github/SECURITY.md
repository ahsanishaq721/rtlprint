# Security policy

## Supported versions

RtlPrint is young (0.1). Only the latest version gets fixes.

## Report a problem privately

Please **don't** open a public issue for a security problem. Use GitHub's private form instead: go to the [Security tab](https://github.com/ahsanishaq721/rtlprint/security) and click **Report a vulnerability**. Only you and the maintainer can see the report.

Say what you found, how to make it happen (a small template or a few lines of code is perfect), and what someone could do with it. I'll reply within 7 days and keep you posted until it's fixed. If you'd like credit in the release notes, say so.

## What counts

RtlPrint often reads templates that someone else wrote: a web form, a webhook, an AI assistant. So these are security problems:

- a template that makes RtlPrint read a file when `allow_files=False`, or a file outside the folder given in `allow_files`
- the MCP server reading a file outside `RTLPRINT_LOGO_DIR`, or writing outside `RTLPRINT_OUTPUT_DIR`
- a small template or picture that makes RtlPrint hang, crash, or use far more memory than the receipt needs
- a ZATCA QR text that decodes to something different from what was encoded

A wrong-looking receipt or a bad error message is a normal bug: please [open an issue](https://github.com/ahsanishaq721/rtlprint/issues/new/choose).
