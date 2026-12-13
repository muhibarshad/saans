import { render } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ReactElement } from "react";

import en from "../../messages/en.json";
import ur from "../../messages/ur.json";

export function renderWithIntl(ui: ReactElement, locale: "en" | "ur" = "en") {
  return render(
    <NextIntlClientProvider locale={locale} messages={locale === "ur" ? ur : en} timeZone="Asia/Karachi">
      <div dir={locale === "ur" ? "rtl" : "ltr"} lang={locale}>
        {ui}
      </div>
    </NextIntlClientProvider>,
  );
}
