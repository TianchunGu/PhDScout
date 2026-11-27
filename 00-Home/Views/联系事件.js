// Project dated team mail from the meeting note into the contact index.
const directions = new Map([["发信", "outgoing"], ["来信", "incoming"]]);
const { contacts } = input;

for (const contact of dv.pages('"09-Contacts"')) {
  if (contact.type !== "contact" || contact.record_state !== "ACTUAL") continue;
  contacts.push(contact);
  if (contact.channel !== "online-meeting" && contact.channel !== "in-person") continue;

  for (const item of contact.file.lists ?? []) {
    if (item.section?.subpath !== "会后跟进记录") continue;
    const direction = directions.get(item.team_mail_direction);
    const time = item.team_mail_at;
    const date = typeof time?.toISODate === "function"
      ? time.toISODate()
      : String(time ?? "").match(/^\d{4}-\d{2}-\d{2}(?=[ T]\d{2}:\d{2})/)?.[0];
    if (!direction || !date) continue;

    const outcome = item.text.replace(/^\*\*.*?\*\*\s*/, "")
      .replace(/\s+\[Gmail [^\]]+\]\(https:\/\/mail\.google\.com\/[^)]+\)$/, "");
    const section = item.section.subpath;
    contacts.push({
      advisor: contact.advisor,
      contact_date: date,
      direction,
      channel: "email",
      outcome,
      teamMail: true,
      file: {
        path: contact.file.path,
        name: section,
        link: dv.sectionLink(contact.file.path, section),
      },
    });
  }
}
