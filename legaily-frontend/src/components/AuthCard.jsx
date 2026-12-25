import React from "react";
import { CloudUpload } from "lucide-react";

/** Layout shared by the sign-in, sign-up and password reset popups. */
const AuthCard = ({ title, pitch, children }) => (
  <div className="panel flex w-full overflow-hidden">
    <div className="hidden w-[44%] flex-col justify-center bg-brand/5 p-9 md:flex">
      <div className="flex flex-col items-center rounded-pill border-2 border-dashed border-brand bg-white px-6 py-9 text-center">
        <CloudUpload className="text-brand" size={40} strokeWidth={1.5} />
        <p className="mt-4 text-[17px] font-semibold leading-snug text-ink">
          {pitch}
        </p>
        <p className="mt-2 text-[14px] text-ink-muted">
          Get it summarised, simplified or translated.
        </p>
      </div>
    </div>

    <div className="min-w-0 flex-1 px-6 py-9 sm:px-10">
      <h2 className="page-title pr-8">{title}</h2>
      {children}
    </div>
  </div>
);

export default AuthCard;
