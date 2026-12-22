import Link from "next/link";
import { Building2, Clock, FileText, MapPin } from "lucide-react";
import { MatchScore } from "@/component/MatchScore";
import { DeadlineBadge, ExpiredBadge, SetAside } from "@/component/JobStatus";
import { Signal } from "@/component/Signal";
import { Tooltip } from "@/component/ui/tooltip";
import { ROUTES } from "@/routes";

/** One job on the board; the whole card links to the job. */
export function JobCard({ card, from = "board" }) {
    return (
        <div className="panel transition-shadow hover:shadow-raise">
            <Link href={ROUTES.job(card.id, from)} className="block p-4">
                <div className="flex items-start gap-3">
                    <span className="grid size-10 shrink-0 place-items-center rounded-md bg-secondary text-muted-foreground">
                        <Building2 className="size-[17px]" />
                    </span>
                    <div className="min-w-0 grow">
                        <Tooltip content={card.role} onlyWhenTruncated>
                            <h3 className="truncate text-[14px] font-medium leading-snug">{card.role}</h3>
                        </Tooltip>
                        <Tooltip content={card.company} onlyWhenTruncated>
                            <p className="mt-1 truncate text-[12.5px] text-muted-foreground">{card.company}</p>
                        </Tooltip>
                    </div>
                    {card.gate ? (
                        <SetAside />
                    ) : card.match == null || card.scored === false ? null : (
                        <MatchScore value={card.match} size="sm" />
                    )}
                </div>
    
                {card.location || card.since ? (
                    <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-[12px] text-muted-foreground">
                        {card.location ? (
                            <span className="inline-flex items-center gap-1">
                                <MapPin className="size-[12px]" />
                                {card.location}
                            </span>
                        ) : null}
                        {card.since ? (
                            <span className="inline-flex items-center gap-1">
                                <Clock className="size-[12px]" />
                                {card.since}
                            </span>
                        ) : null}
                    </div>
                ) : null}
    
                {card.flag ? <div className="mt-3">
                    <Signal kind={card.flag.kind}>{card.flag.text}</Signal>
                </div> : null}

                {card.deadlineAt || card.expiredAt ? (
                    <div className="mt-3 flex flex-wrap gap-1.5">
                        <ExpiredBadge expiredAt={card.expiredAt} />
                        {card.expiredAt ? null : <DeadlineBadge deadlineAt={card.deadlineAt} />}
                    </div>
                ) : null}
    
                {card.file ? (
                    <div className="mt-3 inline-flex items-center gap-1.5 rounded-sm bg-secondary px-2 py-1 font-mono text-[12px] text-muted-foreground">
                        <FileText className="size-[11px]" />
                        {card.file}
                    </div>
                ) : null}
            </Link>
        </div>
    );
}
