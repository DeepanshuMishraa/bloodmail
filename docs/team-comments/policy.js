class Discussion {
  #owner
  #members
  #snapshot
  #comments = []
  #expires

  constructor(owner, members, messages, now) {
    if (!members.length || !messages.length || !Number.isSafeInteger(now)) throw Error("Incomplete share")
    if (members.includes(owner) || [owner, ...members].some(id => typeof id !== "string" || !id.trim())) throw Error("Invalid member")
    this.#owner = owner
    this.#members = new Set(members)
    this.#expires = now + 30 * 86400000
    this.#snapshot = messages.map(({ sender, sent, text, selected, files }) => {
      if (!selected || typeof text !== "string" || !text.trim()) throw Error("Review the message")
      return {
        sender, sent, text, files: files.filter(file => file.selected)
          .map(({ name, bytes }) => ({ name, bytes: structuredClone(bytes) }))
      }
    })
  }

  #authorize(actor, now) {
    if (!this.#owner || !Number.isSafeInteger(now) || now >= this.#expires ||
        actor !== this.#owner && !this.#members.has(actor)) throw Error("Unavailable")
  }

  read(actor, now) {
    this.#authorize(actor, now)
    return structuredClone({
      owner: this.#owner, members: [...this.#members], messages: this.#snapshot,
      comments: this.#comments, expires: this.#expires
    })
  }

  post(actor, now, text) {
    this.#authorize(actor, now)
    if (!text.trim() || text.length > 4000) throw Error("Invalid comment")
    this.#comments.push({ author: actor, at: now, text: text.trim() })
  }

  revoke(actor, now, member) {
    this.#authorize(actor, now)
    if (actor !== this.#owner) throw Error("Unavailable")
    this.#members.delete(member)
  }

  close(actor, now) {
    this.#authorize(actor, now)
    if (actor !== this.#owner) throw Error("Unavailable")
    this.#owner = null
    this.#members.clear()
    this.#snapshot = []
    this.#comments = []
  }
}

if (typeof module !== "undefined") module.exports = Discussion
