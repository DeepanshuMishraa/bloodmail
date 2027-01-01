const token = location.hash.slice(1)
const title = document.querySelector("h1")
const statusText = document.querySelector("#status")
const times = document.querySelector("#times")
const form = document.querySelector("form")
const email = form.querySelector("input")
const date = new Intl.DateTimeFormat(undefined, { weekday: "long", month: "long", day: "numeric" })
const time = new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" })
const zoned = new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit", timeZoneName: "shortOffset" })
const zone = time.resolvedOptions().timeZone

async function request(path, fields = {}) {
  const response = await fetch(path, {
    method: "POST", credentials: "omit", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token, ...fields }), signal: AbortSignal.timeout(25000),
  })
  if (!response.ok) throw response.status
  return response.json()
}

function button(parent, text, action) {
  const b = document.createElement("button")
  b.textContent = text
  b.onclick = action
  parent.append(b)
}

function problem(code, reserving) {
  form.hidden = true
  title.textContent = "Book a time"
  if (code === 410) {
    statusText.textContent = "This link isn’t available right now. Try again later or contact the organizer."
    button(times, "Check availability", load)
  } else if (reserving && ![400, 409, 503].includes(code)) {
    statusText.textContent = "We couldn’t verify your booking. Check with the organizer before trying again."
  } else {
    statusText.textContent = code === 409 ? "That time is no longer free." : code === 400 ?
      "Check the link and your email address." : "The organizer’s calendar is busy or offline. Try again later."
    button(times, "Check availability", load)
  }
}

async function load() {
  times.replaceChildren()
  form.hidden = true
  title.textContent = "Book a time"
  statusText.textContent = "Checking availability…"
  try {
    const { minutes, slots } = await request("/slots")
    statusText.textContent = slots.length ? `${minutes} minutes · ${zone}` : "No free slots. Ask the organizer for another time."
    let day, list
    for (const start of slots) {
      const stamp = start * 1000
      const label = date.format(stamp)
      if (day !== label) {
        day = label
        const heading = document.createElement("h2")
        heading.textContent = day
        list = document.createElement("section")
        times.append(heading, list)
      }
      const repeated = slots.some(other => other !== start && date.format(other * 1000) === label &&
        time.format(other * 1000) === time.format(stamp))
      const end = stamp + minutes * 60000
      const next = date.format(end) === label ? "" : date.format(end) + " "
      const format = repeated ? zoned : time
      button(list, format.format(stamp), () => {
        times.replaceChildren()
        title.textContent = label
        statusText.textContent = `${format.format(stamp)} – ${next}${format.format(end)} · ${zone}`
        form.dataset.start = start
        form.hidden = false
        email.focus()
      })
    }
  } catch (code) { problem(code, false) }
}

form.querySelector("button").onclick = load
form.onsubmit = async event => {
  event.preventDefault()
  const start = Number(form.dataset.start)
  const details = `${title.textContent} · ${statusText.textContent}`
  form.hidden = true
  title.textContent = "Confirming…"
  statusText.textContent = "Checking the calendar one more time."
  try {
    await request("/reserve", { start, email: email.value.trim() })
    title.textContent = "Time reserved"
    statusText.textContent = details
  } catch (code) { problem(code, true) }
}

window.addEventListener("hashchange", () => location.reload())
if (/^[\w-]{43}$/.test(token)) load()
else statusText.textContent = "Check the link or ask the organizer to resend it."
