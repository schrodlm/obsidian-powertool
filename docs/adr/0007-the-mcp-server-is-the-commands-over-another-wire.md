# 7. The MCP server is the commands over another wire

Status: accepted (2026-12-08)

## Context

The queries reach an agent that has a shell: it runs a command and reads what
is printed. Many programs people talk to an agent in give it no shell, a
desktop chat application for one, and take their tools from servers that speak
the Model Context Protocol instead. For those the vault was out of reach.

The protocol changed shape while this was built. Its revisions up to
2025-11-25 open a connection with a handshake, `initialize`, and remember what
was agreed. Revision 2026-07-28 has no handshake: every request names its
protocol version, and a client learns about the server with `server/discover`.
Clients of both kinds are in use.

Three ways to build the server were considered. The protocol's own Python
library does the wire for you, and brings a dozen packages with it, to a
program that so far needs two; everyone who only publishes a site would
install them.
Making the server a second package keeps the first one small and gives two
things to install and release together. And a server of tools only, on the
standard streams, is small: lines of JSON in, lines of JSON out, five methods.

What a tool returns was a second question. The protocol lets a tool return
structured data beside its text, described by a schema. The commands already
print lines made to be read by an agent, short on purpose, and can print JSON.
Returning both would send every answer twice to the clients that pass both on
to the model.

## Decision

`obsidian-powertool mcp` is an MCP server on the standard streams, written
against the specification with the standard library only. It answers both
shapes of the protocol and tells them apart by the request: one that names its
protocol version is answered as revision 2026-07-28 asks, anything else as
after a handshake.

Each query is one tool with the command's name, and so is each command that
writes when the server is started with `--write`.
A tool is put together from the parts its command is put together from, the
query and the lines it is printed in, and returns those lines as text and
nothing else. Its arguments are named after the command's options. Where the
command line packs two things into one word, a tool takes them apart when
that is plain to do: a topic is one text, and `set` takes the field and its
value as two arguments.

The server keeps nothing between calls. The vault is read anew for each, as
when a command is run, so an answer is true of the notes as they are, and what
the owner writes in Obsidian while the agent works is seen by the next call.

Arguments are checked by the server against what each tool declares, and a
mistake in them is an answer the agent reads and corrects, not a protocol
error, as the specification asks. JSON can spell text that a command line
cannot, a NUL character or half of a surrogate pair; such text is refused
there too, before it can reach a note or a note's name.

The server only reads unless it is started with `--write`. Someone who
connects a vault to a chat application expects it to be read, and should not
find out from a changed note that it can also be written. Without `--write`
the tools that write are not in the server at all, so a client cannot call
what it was not shown.

## Consequences

- The program keeps its two dependencies, and one install gives the commands
  and the server.
- A change in the protocol is mine to follow. The tests pin the wire for both
  shapes, and I ran the server against the protocol's own Python client, with
  a handshake and without, before accepting this.
- An agent with a shell and an agent without one read the same answers, so
  what the documentation says about the commands holds for the tools. A command and
  its tool are two short callers of the same parts, and a new option has to
  be given to both.
- A client that wants typed results gets none. If one needs them, the JSON
  the commands print is there to return as structured content.
- A call costs a read of the whole vault, about two seconds for three
  thousand notes. A server that kept the vault in memory would answer faster
  and would have to notice every change made outside it.
- An owner who wants the agent to add to notes has to start the server with
  `--write`. The Claude Desktop extension does not, so it cannot write.
- The hints a tool carries say which tools only read, and that of those that
  write only `set` can replace something. A client may ask the owner before a
  call on that ground; the server itself asks nobody.
