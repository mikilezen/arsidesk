module.exports = {
  packagerConfig: {
    ignore: [
      /^\/src\//,
      /^\/forge\.config\.js$/,
      /^\/tsconfig\.json$/,
      /^\/vite\.config\.mts$/,
    ],
  },
  makers: [
    {
      name: '@electron-forge/maker-squirrel',
      config: {
        name: 'arsidesk',
        authors: 'ArsiDesk',
        description:
          'An autonomous AI agent that operates your Windows computer through the screen, with your permission on every sensitive step.',
        title: 'ArsiDesk',
        setupExe: 'ArsiDesk-Setup.exe',
        noMsi: true,
      },
    },
  ],
  publishers: [
    {
      name: '@electron-forge/publisher-github',
      config: {
        repository: { owner: 'mikilezen', name: 'arsidesk' },
        draft: false,
        prerelease: true,
      },
    },
  ],
};
