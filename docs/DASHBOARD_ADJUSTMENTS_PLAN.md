# Dashboard adjustments

Approved November 24, 2026. The dashboard uses Classroom objects artwork, terracotta primary actions, a peach selected sidebar row and a coral L favicon. The release includes the sage Chalkboard workspace, searchable thread history and all four screen adjustments below.

## Approved for Create

1. **Start in the selected class.** Put the sage chalkboard beside “What are you teaching?” and the topic field directly below it. Offer starters that fit the class. Use **Find a sheet** for the first request and **Send** for follow-ups. Keep the classless entry path for a teacher who skipped class setup.
2. **Keep recent threads short.** Show the selected class’s three most recently updated conversations on desktop and two on phones. Each row shows its topic, class, last activity and sheet count. Keep a compact worksheet preview nearby. When the teacher opens the worksheet, give it priority and collapse the list to **View all threads**.
3. **Make the full semester reachable.** **View all threads** opens a right-hand drawer on desktop and a full-screen view on phones. Search titles, default to the current class, offer **All classes**, and group results by month with the latest activity first. Teachers can also find conversations started before they set up a class. Dismissing history returns focus to the opener and preserves the unsent topic. Choosing a thread restores its conversation, saved class context, and access to its worksheet. A follow-up moves it back to the top of recents.

The thread-list endpoint defaults to the latest 20 across the teacher’s classes. It supports teacher-scoped title search, a class filter and cursor pagination over the saved history. Filters apply before the page limit, and prepared drafts stay hidden. Coverage includes more than 20 threads in one class, duplicate titles across classes, a thread with no class or worksheet, and a search with no matches. The review mockup contains 96 sample threads across four classes. [Try the Chalkboard and thread history](mockups/create-header-options.html)

## Approved screen adjustments

| Surface | Approved adjustment | What to verify |
| --- | --- | --- |
| **Accommodations** | Use a centered list with one row per profile, a **What changes** column and a **Details** control. Use “50% fewer questions” as ordinary instructional text. Place the same illustrated reading guide beside the page title and in the account menu. Keep **New profile** prominent and group the teacher’s profiles below the built-ins. | Compare IEP Reading/Reduced with 504 Extended Time at a glance. All five built-ins retain their configured modifications. Teachers can create, edit and delete their own custom profiles. Student-facing versions keep the same template and theme. |
| **Account menu** | Keep the existing destinations and order. Use the Classes folder beside **Manage classes** and the Billing calculator beside **Billing**. Align icon sizes, leave room around labels and separate **Log out** with a divider. | The menu opens below the account button in the top bar and above it in the sidebar footer. Keyboard users can open it, reach each destination, and dismiss it with Escape. Both placements restore focus on dismissal. |
| **Sidebar Classes and Reteach** | Use the illustrated Classes folder in the sidebar and account menu. For **Reteach**, use worked-example cards with a return arrow, so the destination reads as revisiting a lesson. | **Classes** and **Manage classes** still open the same class folders. **Reteach** operates on the active class. Check the icon at 32 px beside the Create pencil and sage chalkboard. Use the same artwork for the Reteach quick action and landing-page feature. |
| **Billing & Credits** | Use the same page gutters as Accommodations. Lead with the plan and a plain balance, such as **25 of 25 monthly credits remaining**. Group one-time packs separately, with quantity, price and an unambiguous action on each. | Monthly allowance, monthly usage and unspent purchased credits are different quantities. The sample pack amounts and prices match the configured catalog. Check empty usage, exhausted credits, and a paid account with a zero monthly allowance. |

**Billing behavior.** The billing summary supplies the monthly balance, allowance and unspent pack credits. The page preserves a zero allowance and labels purchased credits separately. The Upgrade action follows the configured product mode and checkout availability. The mockup illustrates the existing pack prices and a sample account.

[Compare Accommodations and Billing](mockups/account-pages-adjustments.html) · [Review the account menu and sidebar icons](mockups/navigation-adjustments.html)

## Implementation order

1. Build the approved thread retrieval and Chalkboard flow together. Exercise search, class switching, reopening a saved worksheet, and keyboard dismissal on desktop and phone.
2. Apply the approved navigation artwork wherever it denotes that destination. Check the menu in both placements.
3. Apply the reviewed page layouts to Accommodations and Billing. Check narrow and wide layouts, profile ownership, and billing values against API responses. Reuse the existing terracotta button states and coral L.
