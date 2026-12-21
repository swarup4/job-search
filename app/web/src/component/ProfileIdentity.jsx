"use client";

import { useMemo, useState } from "react";
import { useDispatch, useSelector, useStore } from "react-redux";
import { useFormik } from "formik";
import isEqual from "lodash/isEqual";
import { Pencil, Plus, X } from "lucide-react";
import { ApiError, createProfile, updateAccount, updateProfile } from "@/services";
import { userChanged } from "@/store/auth/authSlice";
import { Panel, PanelBody, PanelHeader, PanelTitle } from "@/component/ui/panel";
import { Field, Input, Select, Textarea } from "@/component/ui/field";
import { Button } from "@/component/ui/button";
import { ProfileSaveBar } from "@/component/ProfileSaveBar";
import { toast } from "@/component/ui/toast";
import {
    identityChanged,
    languageAdded,
    languageLevelChanged,
    languageRemoved,
    linkAdded,
    linkChanged,
    linkRemoved,
    profileSaved,
} from "@/store/profile/profileSlice";
import { useDebounce } from "@/hooks/useDebounce";
import { profileIdentitySchema } from "@/util/schema";
import { initials } from "@/util/helper";

/** The account row owns name, email and role; the profile row owns the rest. */
const ACCOUNT_FIELDS = ["name", "role"];
const PROFILE_FIELDS = ["headline", "phone", "location", "summary", "links", "languages"];

/** The changed subset of `fields`, or null — a PATCH must never carry an untouched field. */
function changedFields(state, fields) {
    const { identity, saved } = state.profile;
    if (!saved) return null;

    const changed = fields.filter((f) => !isEqual(identity[f], saved[f]));
    return changed.length ? Object.fromEntries(changed.map((f) => [f, identity[f]])) : null;
}

export function ProfileIdentity() {
    const identity = useSelector((state) => state.profile.identity);
    const exists = useSelector((state) => state.profile.exists);
    // Derived, not flagged, so typing a change and undoing it disables Save again.
    const dirty = useSelector((state) =>
        Boolean(changedFields(state, ACCOUNT_FIELDS) || changedFields(state, PROFILE_FIELDS)),
    );
    const store = useStore();
    const dispatch = useDispatch();
    const { schedule, flush } = useDebounce();

    // Stored data can already be invalid — the fixture ships "[YOUR EMAIL]". Marking
    // those fields touched up front flags them on load, rather than waiting for a blur
    // the user has no reason to perform.
    const initialTouched = useMemo(() => {
        try {
            profileIdentitySchema.validateSync(identity, { abortEarly: false });
            return {};
        } catch (error) {
            return Object.fromEntries((error.inner ?? []).map((e) => [e.path, true]));
        }
        // Only the values the form opened with; later edits validate on their own.
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    const formik = useFormik({
        initialValues: identity,
        initialTouched,
        validationSchema: profileIdentitySchema,
        validateOnMount: true,
        onSubmit: async (values) => {
            // Anything still waiting on the debounce belongs in this save.
            flush();
            try {
                // Read the store rather than `values`: a debounced keystroke that was
                // just flushed is in the store, not yet in Formik's copy.
                const state = store.getState();

                // The two rows are saved independently, so each endpoint is called only
                // when its own fields moved. Name and role live on the account; email is
                // absent on purpose, being the login key the server will not change here.
                const changes = changedFields(state, ACCOUNT_FIELDS);
                if (changes) {
                    const account = await updateAccount(changes);
                    // Keep the signed-in copy in step, or the sidebar goes stale.
                    dispatch(userChanged({ name: account.name, role: account.role }));
                }

                // Creating needs the whole body; updating is a PATCH, so it carries
                // only the fields that moved.
                if (!exists) {
                    const { headline, phone, location, summary, links, languages } =
                        state.profile.identity;
                    await createProfile({ headline, phone, location, summary, links, languages });
                } else {
                    const personal = changedFields(state, PROFILE_FIELDS);
                    if (personal) await updateProfile(personal);
                }

                dispatch(profileSaved());
                toast.success("Personal details saved.");
            } catch (error) {
                toast.error(error instanceof ApiError ? error.message : "Could not save.");
            }
        },
    });

    const { values, touched, errors, isSubmitting } = formik;

    const bind = (field) => ({
        ...formik.getFieldProps(field),
        onChange: (e) => {
            formik.handleChange(e);
            const { value } = e.target;
            schedule(field, () => dispatch(identityChanged({ field, value })));
        },
    });
    const error = (key) => touched[key] && errors[key];

    // Structural link edits reach the store at once; only the typed value waits.
    function addLink(label) {
        flush();
        dispatch(linkAdded(label));
        formik.setFieldValue("links", [...values.links, { label, value: "" }]);
    }

    function removeLink(index) {
        flush();
        dispatch(linkRemoved(index));
        formik.setFieldValue(
            "links",
            values.links.filter((_, i) => i !== index)
        );
    }

    return (
        <form onSubmit={formik.handleSubmit} noValidate className="flex flex-col gap-5">
            <ProfileSaveBar isSubmitting={isSubmitting} dirty={dirty} />

            <Panel>
                <PanelHeader>
                    <PanelTitle>Personal details</PanelTitle>
                </PanelHeader>
                <PanelBody className="flex flex-col gap-5 py-5">
                    <div className="flex flex-wrap items-center gap-4">
                        <span className="grid size-16 shrink-0 place-items-center rounded-full bg-primary-tint text-[20px] font-semibold text-primary">
                            {initials(values.name)}
                        </span>
                        <div className="min-w-0">
                            <p className="text-[18px] font-semibold">
                                {values.name || "Unnamed"}
                            </p>
                            <p className="mt-0.5 text-[13.5px] text-muted-foreground">
                                {values.headline || "No headline"}
                            </p>
                        </div>
                        <span className="grow" />
                        <Button type="button" variant="outline" size="sm">
                            <Pencil />
                            Replace photo
                        </Button>
                    </div>

                    <div className="grid grid-cols-[minmax(0,1fr)] gap-5 sm:grid-cols-2">
                        <Field label="Full name" error={error("name")}>
                            <Input invalid={Boolean(error("name"))} {...bind("name")} />
                        </Field>

                        <Field
                            label="Headline"
                            hint="Context for scoring. Never written into the resume."
                            error={error("headline")}
                        >
                            <Input
                                invalid={Boolean(error("headline"))}
                                {...bind("headline")}
                            />
                        </Field>

                        <Field
                            label="Role"
                            hint="Your current job title."
                            error={error("role")}
                        >
                            <Input
                                placeholder="Technical Lead"
                                invalid={Boolean(error("role"))}
                                {...bind("role")}
                            />
                        </Field>

                        <Field
                            label="Email"
                            hint="Your sign-in address. Changing it is not part of this form."
                        >
                            <Input type="email" readOnly value={values.email} />
                        </Field>

                        <Field label="Phone" error={error("phone")}>
                            <Input
                                type="tel"
                                invalid={Boolean(error("phone"))}
                                {...bind("phone")}
                            />
                        </Field>

                        <Field
                            label="Location"
                            className="sm:col-span-2"
                            error={error("location")}
                        >
                            <Input
                                invalid={Boolean(error("location"))}
                                {...bind("location")}
                            />
                        </Field>
                    </div>

                    <div>
                        <p className="mb-2.5 text-[13px] font-medium">Links</p>
                        <div className="flex flex-col gap-3">
                            {values.links.map((link, i) => (
                                <div
                                    key={link.label}
                                    className="flex flex-wrap items-center gap-3"
                                >
                                    <span className="w-20 shrink-0 text-[13px] text-muted-foreground">
                                        {link.label}
                                    </span>
                                    <Field className="min-w-[240px] grow">
                                        <Input
                                            {...formik.getFieldProps(`links.${i}.value`)}
                                            onChange={(e) => {
                                                formik.handleChange(e);
                                                const { value } = e.target;
                                                schedule(`links.${i}`, () =>
                                                    dispatch(
                                                        linkChanged({ index: i, value })
                                                    )
                                                );
                                            }}
                                        />
                                    </Field>
                                    <button
                                        type="button"
                                        aria-label={`Remove ${link.label}`}
                                        onClick={() => removeLink(i)}
                                        className="grid size-9 shrink-0 place-items-center rounded-sm text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground"
                                    >
                                        <X className="size-[14px]" />
                                    </button>
                                </div>
                            ))}
                            <AddLink
                                taken={values.links.map((l) => l.label)}
                                onAdd={addLink}
                            />
                        </div>
                    </div>
                </PanelBody>
            </Panel>

            <Panel>
                <PanelHeader>
                    <PanelTitle>Professional summary</PanelTitle>
                </PanelHeader>
                <PanelBody className="py-5">
                    <Textarea className="min-h-[124px]" {...bind("summary")} />
                </PanelBody>
            </Panel>

            <ProfileLanguages />
        </form>
    );
}

const LEVELS = [
    { value: "native", label: "Native" },
    { value: "fluent", label: "Fluent" },
    { value: "professional", label: "Professional" },
    { value: "conversational", label: "Conversational" },
    { value: "basic", label: "Basic" },
];
const MAX_LANGUAGES = 20;

/**
 * The languages you speak, saved with the personal details. Edited in the store
 * directly rather than through Formik: each change is a whole-list edit, like a link
 * being added or removed, and the save bar reads the store's diff.
 */
function ProfileLanguages() {
    const { languages } = useSelector((state) => state.profile.identity);
    const dispatch = useDispatch();
    const [name, setName] = useState("");
    const [level, setLevel] = useState("professional");

    const trimmed = name.trim();
    const taken = languages.some((l) => l.name.toLowerCase() === trimmed.toLowerCase());
    const canAdd = trimmed && !taken && trimmed.length <= 40 && languages.length < MAX_LANGUAGES;

    function add() {
        if (!canAdd) return;
        dispatch(languageAdded({ name: trimmed, level }));
        setName("");
    }

    return (
        <Panel>
            <PanelHeader>
                <PanelTitle>Languages</PanelTitle>
            </PanelHeader>
            <PanelBody className="flex flex-col gap-3 py-5">
                <p className="text-[12.5px] leading-relaxed text-muted-foreground">
                    Used when a posting requires a language. Never written into the resume.
                </p>

                {languages.map((language, i) => (
                    <div key={language.name} className="flex flex-wrap items-center gap-3">
                        <span className="min-w-[120px] grow text-[14px]">{language.name}</span>
                        <Select
                            aria-label={`${language.name} level`}
                            className="h-9 w-[170px] text-[13px]"
                            value={language.level}
                            onChange={(e) =>
                                dispatch(languageLevelChanged({ index: i, level: e.target.value }))
                            }
                        >
                            {LEVELS.map((option) => (
                                <option key={option.value} value={option.value}>
                                    {option.label}
                                </option>
                            ))}
                        </Select>
                        <button
                            type="button"
                            aria-label={`Remove ${language.name}`}
                            onClick={() => dispatch(languageRemoved(i))}
                            className="grid size-9 shrink-0 place-items-center rounded-sm text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground"
                        >
                            <X className="size-[14px]" />
                        </button>
                    </div>
                ))}

                <div className="flex flex-wrap items-center gap-3">
                    <Input
                        className="h-9 min-w-[160px] grow text-[13px]"
                        placeholder="Add a language, e.g. German"
                        maxLength={40}
                        value={name}
                        onChange={(e) => setName(e.target.value)}
                        onKeyDown={(e) => {
                            // Enter would submit the whole personal-details form.
                            if (e.key === "Enter") {
                                e.preventDefault();
                                add();
                            }
                        }}
                    />
                    <Select
                        aria-label="Level"
                        className="h-9 w-[170px] text-[13px]"
                        value={level}
                        onChange={(e) => setLevel(e.target.value)}
                    >
                        {LEVELS.map((option) => (
                            <option key={option.value} value={option.value}>
                                {option.label}
                            </option>
                        ))}
                    </Select>
                    <Button type="button" size="sm" variant="outline" onClick={add} disabled={!canAdd}>
                        <Plus />
                        Add
                    </Button>
                </div>
                {taken ? <p className="text-[12px] text-risk-ink">{trimmed} is already listed.</p> : null}
            </PanelBody>
        </Panel>
    );
}

/** Labels are the key the rows render by, so a new one may not collide. */
function AddLink({ taken, onAdd }) {
    const [label, setLabel] = useState(null);

    function commit() {
        const next = (label ?? "").trim();
        if (next && !taken.includes(next)) onAdd(next);
        setLabel(null);
    }

    if (label === null) {
        return (
            <button
                type="button"
                onClick={() => setLabel("")}
                className="inline-flex w-fit items-center gap-1.5 text-[13px] font-medium text-primary hover:underline"
            >
                <Plus className="size-[14px]" />
                Add link
            </button>
        );
    }

    return (
        <Input
            autoFocus
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            onBlur={commit}
            onKeyDown={(e) => {
                if (e.key === "Enter") {
                    e.preventDefault();
                    commit();
                } else if (e.key === "Escape") {
                    setLabel(null);
                }
            }}
            placeholder="Link label — LinkedIn, GitHub, Portfolio…"
            className="w-fit min-w-[280px]"
        />
    );
}
