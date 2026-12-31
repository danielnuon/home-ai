/** @file The time of a change in the browser's own time zone, in plain words. */

/** Format a change timestamp as Today/Yesterday or full date in local time. */
export function changeTime(at: string, now: Date = new Date()): string {
  const date = new Date(at);
  if (Number.isNaN(date.getTime())) {
    return "";
  }

  const nowLocal = new Date(now);
  const todayKey = dateToKey(nowLocal);
  const dateKey = dateToKey(date);
  const yesterdayKey = getYesterdayKey(nowLocal);

  if (dateKey === todayKey) {
    return `Today, ${formatTime(date)}`;
  }

  if (dateKey === yesterdayKey) {
    return `Yesterday, ${formatTime(date)}`;
  }

  return `${formatDay(date)}, ${formatMonth(date)}, ${formatTime(date)}`;
}

function dateToKey(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function getYesterdayKey(date: Date): string {
  const yesterday = new Date(date);
  yesterday.setDate(yesterday.getDate() - 1);
  return dateToKey(yesterday);
}

function formatTime(date: Date): string {
  const formatter = new Intl.DateTimeFormat("en-US", {
    hour: "numeric",
    minute: "2-digit",
    hour12: true,
  });
  return formatter.format(date);
}

function formatDay(date: Date): string {
  const formatter = new Intl.DateTimeFormat("en-US", {
    weekday: "long",
  });
  return formatter.format(date);
}

function formatMonth(date: Date): string {
  const formatter = new Intl.DateTimeFormat("en-US", {
    month: "long",
    day: "numeric",
  });
  return formatter.format(date);
}
