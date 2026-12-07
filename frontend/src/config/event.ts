/** Product and event information shown in the header, the event card and the welcome screen. */
export const PRODUCT_NAME = 'Houston.ai'

export const EVENT = {
  name: 'AI Hackathon @ Reply',
  host: 'Reply',
  organizer: 'Johannes Sommer',
  /** ISO date (YYYY-MM-DD). */
  date: '2026-12-07',
  location: {
    street: 'Luise-Ullrich-Straße 14',
    postalCode: '80636',
    city: 'München',
    /** Short English city name for compact places like the header. */
    cityShort: 'Munich',
    country: 'Germany',
  },
}

export const eventDateLabel = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
}).format(new Date(`${EVENT.date}T12:00:00`))

export const eventAddress = `${EVENT.location.street}, ${EVENT.location.postalCode} ${EVENT.location.city}, ${EVENT.location.country}`

export const eventMapUrl = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(eventAddress)}`
